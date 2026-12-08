# kernel_ptechos

Documentación detallada del estado actual y arquitectura del proyecto: [docs/RESUMEN_PROYECTO.md](docs/RESUMEN_PROYECTO.md).

## Setup

### Windows (PowerShell)
```powershell
.\windows_precompile.ps1
```

### macOS (Homebrew)
```bash
sh macos_precompile.sh
```

### Linux (Ubuntu / Debian)
```bash
sh ubuntu_preecompile.sh
```

## Build & Run

Compilar y ejecutar en QEMU (Windows y Linux):
```bash
cargo run
```

O en Windows mediante el script auxiliar:
```powershell
.\run.ps1
```

Desde VS Code (F5), en el panel *Run and Debug*:
- **Run kernel (QEMU, debug/release)**: compila y ejecuta en QEMU.
- **Debug kernel (QEMU + LLDB)**: arranca QEMU pausado con gdbstub (`:1234`) y adjunta LLDB; permite breakpoints en el código Rust. Requiere la extensión CodeLLDB (`vadimcn.vscode-lldb`).

Solo generar la imagen booteable:
```bash
cargo bootimage --target x86_64-hft.json
```
