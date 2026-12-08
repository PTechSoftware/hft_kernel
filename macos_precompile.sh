#!/bin/sh
# Setup de entorno para kernel_ptechos en macOS (requiere Homebrew)
set -e

brew install qemu
rustup component add rust-src llvm-tools-preview
cargo install bootimage --version 0.10.3 --force
