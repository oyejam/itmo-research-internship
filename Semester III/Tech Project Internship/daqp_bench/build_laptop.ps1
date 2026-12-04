# build_laptop.ps1 - compile DAQP and the wrapper into two shared libraries for the laptop tests:
#   build\daqp64.dll   double precision (what the board firmware uses)
#   build\daqp32.dll   single precision (shows that DAQP does not converge on this QP in single precision)
# Run from this folder:  .\build_laptop.ps1
$ErrorActionPreference = "Stop"
$gcc = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.UCRT_*\mingw64\bin\gcc.exe").FullName
New-Item -ItemType Directory -Force build | Out-Null
$src = @((Get-ChildItem daqp\src\*.c).FullName) + "daqp_wrap.c"
& $gcc -O2 -shared -Idaqp\include -I. -o build\daqp64.dll @src
& $gcc -O2 -shared -DDAQP_SINGLE_PRECISION -Idaqp\include -I. -o build\daqp32.dll @src
Get-ChildItem build
