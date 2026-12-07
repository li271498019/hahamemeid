//! HahaAgent v6 integer inference, bit-exact with `HahaAgent.infer(bytes)` / `infer_int.py`.
//!
//! hidden: acc = b + Σ W·h ; h' = acc<=0 ? 0 : min(127, (acc*M + 2^23) >> 24)
//! output: y = b + Σ W·h (no scaling). Action = argmax, ties -> lowest index.
//! Blob layout (big-endian): magic 'HGD1' | ver=1 | SH=24 | u16 0 | u64 M1 | u64 M2 |
//!   i8 W1[96][153] | i32 b1[96] | i8 W2[56][96] | i32 b2[56] | i8 W3[4][56] | i32 b3[4]

pub const IN_DIM: usize = 153;
pub const H1: usize = 96;
pub const H2: usize = 56;
pub const N_OUT: usize = 4;
pub const SH: u32 = 24;
pub const BLOB_LEN: usize = 24 + H1 * IN_DIM + 4 * H1 + H2 * H1 + 4 * H2 + N_OUT * H2 + 4 * N_OUT;

/// SWAR packing: 3 signed lanes of 21 bits per i64 (lane l weighted 2^(21·l)).
const LANES: usize = 3;
const LANE_BITS: u32 = 21;
const LANE_LIM: i64 = 1 << 20;
const P1: usize = H1 / LANES; // 32 words
const P2: usize = (H2 + LANES - 1) / LANES; // 19 words (last lane zero-padded)

/// Split an i64 holding l0 + l1·2^21 + l2·2^42 (each |l| < 2^20) into its exact lanes.
#[inline(always)]
fn unpack3(v: i64) -> [i64; 3] {
    let l0 = (v << 43) >> 43;
    let v1 = (v - l0) >> 21;
    let l1 = (v1 << 43) >> 43;
    let l2 = (v1 - l1) >> 21;
    [l0, l1, l2]
}

pub struct Model {
    pub m1: i64,
    pub m2: i64,
    /// column-major copies (input-major) used for zero-skipping; exact same sums.
    w1t: Vec<i32>,
    w2t: Vec<i32>,
    /// SWAR-packed columns: lane pair (j even, j odd) as w_even + w_odd * 2^32 (exact integers).
    w1p: Vec<i64>,
    w2p: Vec<i64>,
    w1: Vec<i8>,
    b1: Vec<i64>,
    w2: Vec<i8>,
    b2: Vec<i64>,
    w3: Vec<i8>,
    b3: Vec<i64>,
}

fn be_i32(b: &[u8]) -> i64 {
    i32::from_be_bytes([b[0], b[1], b[2], b[3]]) as i64
}

impl Model {
    pub fn from_blob(blob: &[u8]) -> Model {
        assert_eq!(blob.len(), BLOB_LEN, "weights length");
        assert_eq!(&blob[0..4], &[0x48, 0x47, 0x44, 0x31], "magic");
        assert_eq!(blob[4], 1, "version");
        assert_eq!(blob[5] as u32, SH, "SH");
        let m1 = u64::from_be_bytes(blob[8..16].try_into().unwrap()) as i64;
        let m2 = u64::from_be_bytes(blob[16..24].try_into().unwrap()) as i64;
        let mut o = 24;
        let take_w = |n: usize, o: &mut usize| -> Vec<i8> {
            let v = blob[*o..*o + n].iter().map(|&x| x as i8).collect();
            *o += n;
            v
        };
        let w1 = take_w(H1 * IN_DIM, &mut o);
        let b1 = (0..H1).map(|j| be_i32(&blob[o + 4 * j..])).collect::<Vec<_>>();
        o += 4 * H1;
        let w2 = take_w(H2 * H1, &mut o);
        let b2 = (0..H2).map(|j| be_i32(&blob[o + 4 * j..])).collect::<Vec<_>>();
        o += 4 * H2;
        let w3 = take_w(N_OUT * H2, &mut o);
        let b3 = (0..N_OUT).map(|j| be_i32(&blob[o + 4 * j..])).collect::<Vec<_>>();
        o += 4 * N_OUT;
        assert_eq!(o, blob.len());
        // i32 fast path is safe iff |b| + 153*128*127 < 2^31 (true for v6: checked here).
        assert!(b1.iter().chain(b2.iter()).all(|b| b.abs() < (1 << 30)));
        let mut w1t = vec![0i32; IN_DIM * H1];
        for j in 0..H1 {
            for i in 0..IN_DIM {
                w1t[i * H1 + j] = w1[j * IN_DIM + i] as i32;
            }
        }
        let mut w2t = vec![0i32; H1 * H2];
        for j in 0..H2 {
            for i in 0..H1 {
                w2t[i * H2 + j] = w2[j * H1 + i] as i32;
            }
        }
        // 3-lane SWAR needs every partial sum |Σ w·x| < 2^20 per lane. Check the worst case
        // for these weights (inputs |x| <= 128 for layer 1, hidden h <= 127 for layer 2).
        for j in 0..H1 {
            let m: i64 = (0..IN_DIM).map(|i| (w1[j * IN_DIM + i] as i64).abs()).sum();
            assert!(m * 128 < LANE_LIM, "layer-1 lane bound");
        }
        for j in 0..H2 {
            let m: i64 = (0..H1).map(|i| (w2[j * H1 + i] as i64).abs()).sum();
            assert!(m * 127 < LANE_LIM, "layer-2 lane bound");
        }
        let pack = |wt: &Vec<i32>, rows: usize, cols: usize, words: usize| -> Vec<i64> {
            let mut v = vec![0i64; rows * words];
            for i in 0..rows {
                for p in 0..words {
                    let mut acc = 0i64;
                    for l in 0..LANES {
                        let j = LANES * p + l;
                        if j < cols {
                            acc += (wt[i * cols + j] as i64) << (LANE_BITS * l as u32);
                        }
                    }
                    v[i * words + p] = acc;
                }
            }
            v
        };
        let w1p = pack(&w1t, IN_DIM, H1, P1);
        let w2p = pack(&w2t, H1, H2, P2);
        Model { m1, m2, w1t, w2t, w1p, w2p, w1, b1, w2, b2, w3, b3 }
    }

    #[inline(always)]
    fn requant(acc: i64, m: i64) -> i64 {
        if acc <= 0 {
            0
        } else {
            // acc*M fits easily in i64 (|acc| < 2^19, M < 2^16 for v6; spec §3.3).
            debug_assert!(acc < (1 << 40) && m < (1 << 20));
            let v = (acc * m + (1i64 << (SH - 1))) >> SH;
            if v > 127 { 127 } else { v }
        }
    }

    /// SWAR path used by the guest: three 21-bit signed lanes per i64 word, register-blocked,
    /// over the nonzero inputs only. Each word is the exact integer l0 + l1·2^21 + l2·2^42;
    /// `from_blob` asserts every lane's worst-case |Σ w·x| < 2^20 for these weights, so
    /// products/sums never overflow and `unpack3` recovers the lanes exactly. Biases are added
    /// after unpacking. Asserted == logits_ref natively at every step (fastcheck/equiv).
    pub fn logits_swar(&self, x: &[i8; IN_DIM]) -> [i64; N_OUT] {
        const C1: usize = 16; // register block (words) for layer 1: 2 blocks
        const C2: usize = P2; // layer 2: one block of 19 words
        let mut nzo = [0u32; IN_DIM];
        let mut nzv = [0i64; IN_DIM];
        let mut n = 0;
        for i in 0..IN_DIM {
            if x[i] != 0 {
                nzo[n] = (i * P1) as u32;
                nzv[n] = x[i] as i64;
                n += 1;
            }
        }
        let mut acc1 = [0i64; P1];
        for c in 0..P1 / C1 {
            let mut a = [0i64; C1];
            for t in 0..n {
                let o = nzo[t] as usize + c * C1;
                let col: &[i64; C1] = self.w1p[o..o + C1].try_into().unwrap();
                let xv = nzv[t];
                for p in 0..C1 {
                    a[p] += col[p] * xv;
                }
            }
            acc1[c * C1..(c + 1) * C1].copy_from_slice(&a);
        }
        let mut nho = [0u32; H1];
        let mut nhv = [0i64; H1];
        let mut m = 0;
        for p in 0..P1 {
            let l = unpack3(acc1[p]);
            for k in 0..LANES {
                let j = LANES * p + k;
                let h = Self::requant(l[k] + self.b1[j], self.m1);
                if h != 0 {
                    nho[m] = (j * P2) as u32;
                    nhv[m] = h;
                    m += 1;
                }
            }
        }
        let mut a2 = [0i64; C2];
        for t in 0..m {
            let o = nho[t] as usize;
            let col: &[i64; C2] = self.w2p[o..o + C2].try_into().unwrap();
            let hv = nhv[t];
            for q in 0..C2 {
                a2[q] += col[q] * hv;
            }
        }
        let mut h2 = [0i64; H2];
        for q in 0..P2 {
            let l = unpack3(a2[q]);
            for k in 0..LANES {
                let j = LANES * q + k;
                if j < H2 {
                    h2[j] = Self::requant(l[k] + self.b2[j], self.m2);
                }
            }
        }
        let mut y = [0i64; N_OUT];
        for k in 0..N_OUT {
            let row = &self.w3[k * H2..(k + 1) * H2];
            let mut acc = self.b3[k];
            for j in 0..H2 {
                acc += row[j] as i64 * h2[j];
            }
            y[k] = acc;
        }
        y
    }

    /// Fast path used by the guest: identical integer sums, but iterates input-major and
    /// skips zero activations (x_i == 0 or ReLU-zero h1_i contribute exactly 0).
    /// Partial sums are bounded by Σ|W||x| ≤ 153·128·127 < 2^22, so i32 cannot overflow.
    pub fn logits(&self, x: &[i8; IN_DIM]) -> [i64; N_OUT] {
        let mut a1 = [0i32; H1];
        for j in 0..H1 {
            a1[j] = self.b1[j] as i32;
        }
        for i in 0..IN_DIM {
            let xi = x[i] as i32;
            if xi == 0 {
                continue;
            }
            let col = &self.w1t[i * H1..(i + 1) * H1];
            for j in 0..H1 {
                a1[j] += col[j] * xi;
            }
        }
        let mut a2 = [0i32; H2];
        for j in 0..H2 {
            a2[j] = self.b2[j] as i32;
        }
        for i in 0..H1 {
            let hi = Self::requant(a1[i] as i64, self.m1) as i32;
            if hi == 0 {
                continue;
            }
            let col = &self.w2t[i * H2..(i + 1) * H2];
            for j in 0..H2 {
                a2[j] += col[j] * hi;
            }
        }
        let mut h2 = [0i64; H2];
        for j in 0..H2 {
            h2[j] = Self::requant(a2[j] as i64, self.m2);
        }
        let mut y = [0i64; N_OUT];
        for k in 0..N_OUT {
            let row = &self.w3[k * H2..(k + 1) * H2];
            let mut acc = self.b3[k];
            for j in 0..H2 {
                acc += row[j] as i64 * h2[j];
            }
            y[k] = acc;
        }
        y
    }

    /// Reference path: literal port of infer_int.forward (row-major, i64).
    pub fn logits_ref(&self, x: &[i8; IN_DIM]) -> [i64; N_OUT] {
        let mut h1 = [0i64; H1];
        for j in 0..H1 {
            let row = &self.w1[j * IN_DIM..(j + 1) * IN_DIM];
            let mut acc = self.b1[j];
            for i in 0..IN_DIM {
                acc += row[i] as i64 * x[i] as i64;
            }
            h1[j] = Self::requant(acc, self.m1);
        }
        let mut h2 = [0i64; H2];
        for j in 0..H2 {
            let row = &self.w2[j * H1..(j + 1) * H1];
            let mut acc = self.b2[j];
            for i in 0..H1 {
                acc += row[i] as i64 * h1[i];
            }
            h2[j] = Self::requant(acc, self.m2);
        }
        let mut y = [0i64; N_OUT];
        for k in 0..N_OUT {
            let row = &self.w3[k * H2..(k + 1) * H2];
            let mut acc = self.b3[k];
            for j in 0..H2 {
                acc += row[j] as i64 * h2[j];
            }
            y[k] = acc;
        }
        y
    }
}

/// argmax with strict '>' (ties keep the lowest index).
pub fn argmax(y: &[i64; N_OUT]) -> u8 {
    let mut best = y[0];
    let mut a = 0u8;
    for i in 1..N_OUT {
        if y[i] > best {
            best = y[i];
            a = i as u8;
        }
    }
    a
}
