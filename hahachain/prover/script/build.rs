fn main() {
    println!("cargo:rerun-if-env-changed=HAHA_PROFILE");
    println!("cargo:rerun-if-env-changed=HAHA_OLDPATH");
    let mut args = sp1_build::BuildArgs::default();
    if std::env::var("HAHA_PROFILE").map(|v| v == "1").unwrap_or(false) {
        args.features.push("profile".to_string());
    }
    if std::env::var("HAHA_OLDPATH").map(|v| v == "1").unwrap_or(false) {
        args.features.push("oldpath".to_string());
    }
    sp1_build::build_program_with_args("../program", args)
}
