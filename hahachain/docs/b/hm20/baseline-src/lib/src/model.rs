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

pub struct Model {
    pub m1: i64,
    pub m2: i64,
    /// column-major copies (input-major) used for zero-skipping; exact same sums.
    w1t: Vec<i32>,
    w2t: Vec<i32>,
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
        Model { m1, m2, w1t, w2t, w1, b1, w2, b2, w3, b3 }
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
