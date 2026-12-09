use std::{path::Path, process::Command};

fn git(args: &[&str]) -> Option<String> {
    let output = Command::new("git").args(args).output().ok()?;
    let value = String::from_utf8(output.stdout).ok()?;
    output.status.success().then(|| value.trim().to_owned())
}

fn watch_git_path(name: &str) {
    if let Some(path) = git(&["rev-parse", "--path-format=absolute", "--git-path", name]) {
        if Path::new(&path).exists() {
            println!("cargo:rerun-if-changed={path}");
        }
    }
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    git(&["rev-parse", "--verify", "HEAD"]).expect("Build from a Git checkout with a valid HEAD");

    watch_git_path("HEAD");
    watch_git_path("packed-refs");
    if let Some(reference) = git(&["symbolic-ref", "--quiet", "HEAD"]) {
        watch_git_path(&reference);
        // A ref stored in packed-refs can become a loose ref on the next commit.
        if let Some(parent) = Path::new(&reference).parent().and_then(Path::to_str) {
            watch_git_path(parent);
        }
    }

    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("linux") {
        println!("cargo:rerun-if-changed=metadata.x");
        let root = std::env::var("CARGO_MANIFEST_DIR").expect("Cargo provides the package path");
        println!("cargo:rustc-link-arg-bin=rf-transmitter=-T{root}/metadata.x");
    }
}
