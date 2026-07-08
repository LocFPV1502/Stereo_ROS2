# ============================================================
# setup_windows_poc.ps1
#   One-click setup: WSL2 + Docker + usbipd + VcXsrv + Stereo_ROS2
#   Run in PowerShell as ADMINISTRATOR
# ============================================================
# Usage:
#   powershell -ExecutionPolicy Bypass -File setup_windows_poc.ps1
#   powershell -ExecutionPolicy Bypass -File setup_windows_poc.ps1 -SkipWSL -SkipDocker
# ============================================================

param(
    [switch]$SkipWSL,
    [switch]$SkipDocker,
    [switch]$SkipXServer,
    [switch]$SkipUsbipd,
    [switch]$SkipBuild,
    [switch]$CloneOnly,
    [switch]$AttachCameras,
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$Host.UI.RawUI.WindowTitle = "Stereo_ROS2 - Windows PoC Setup"

$REPO_URL = "https://github.com/LocFPV1502/Stereo_ROS2.git"
$REPO_DIR = "$env:USERPROFILE\Stereo_ROS2"
$WSL_REPO_DIR = "~/Stereo_ROS2"
$DOCKER_URL = "https://desktop.docker.com/win/stable/Docker%20Desktop%20Installer.exe"
$VCXSRV_URL = "https://sourceforge.net/projects/vcxsrv/files/latest/download"
$VCXSRV_EXE = "$env:TEMP\vcxsrv_installer.exe"

$CYAN = "Cyan"
$GREEN = "Green"
$YELLOW = "Yellow"
$RED = "Red"
$WHITE = "White"

function Write-Banner { Write-Host "`n========================================" -ForegroundColor $CYAN; Write-Host "  $args" -ForegroundColor $CYAN; Write-Host "========================================" -ForegroundColor $CYAN }
function Write-Info    { Write-Host "[INFO] $args" -ForegroundColor $GREEN }
function Write-Warn    { Write-Host "[WARN] $args" -ForegroundColor $YELLOW }
function Write-Error   { Write-Host "[ERROR] $args" -ForegroundColor $RED }
function Write-Step    { Write-Host "`n>>> $args" -ForegroundColor $CYAN }

# ============================================================
# Check admin
# ============================================================
function Test-Admin {
    $isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole] "Administrator")
    if (-not $isAdmin) {
        Write-Error "Script nay CAN chay voi quyen ADMINISTRATOR."
        Write-Info "Click chuot phai vao PowerShell -> Run as Administrator"
        exit 1
    }
}

# ============================================================
# Check system
# ============================================================
function Test-System {
    Write-Banner "Kiem Tra He Thong"
    
    $build = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion").CurrentBuild
    Write-Info "Windows Build: $build"
    if ([int]$build -lt 19041) {
        Write-Error "Can Windows 10 Build 19041+ hoac Windows 11. Build hien tai: $build"
        Write-Info "Update Windows: Settings -> Update & Security -> Check for updates"
        exit 1
    }
    Write-Info "Windows build OK (>= 19041)."

    $totalRAM = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
    Write-Info "RAM: $([math]::Round($totalRAM, 1)) GB"
    if ($totalRAM -lt 7.5) {
        Write-Warn "RAM < 8GB. Khuyen nghi toi thieu 8GB."
    }

    $freeDisk = (Get-PSDrive C).Free / 1GB
    Write-Info "Disk C: $([math]::Round($freeDisk, 1)) GB free"
    if ($freeDisk -lt 20) {
        Write-Warn "Disk < 20GB free. Docker image can ~8GB + OS."
    }
    
    Write-Info "Virtualization: " -NoNewline
    $virt = (Get-ComputerInfo -Property HyperVisorPresent).HyperVisorPresent
    if ($virt) { Write-Host "ENABLED" -ForegroundColor $GREEN }
    else { Write-Host "DISABLED - Can enable trong BIOS" -ForegroundColor $RED; exit 1 }
}

# ============================================================
# WSL2
# ============================================================
function Install-WSL2 {
    if ($SkipWSL) { Write-Info "Skip WSL2."; return }
    Write-Banner "Cai Dat WSL2 + Ubuntu 22.04"
    
    $wslInstalled = (wsl --status 2>&1) -match "Default Version: 2"
    if ($wslInstalled) {
        Write-Info "WSL2 da duoc cai dat."
        wsl -l -v 2>&1 | ForEach-Object { Write-Info $_ }
    } else {
        Write-Step "Dang cai WSL2 + Ubuntu 22.04..."
        wsl --install -d Ubuntu-22.04 --no-launch 2>&1 | ForEach-Object { Write-Info $_ }
        
        Write-Warn "NEED REBOOT. Sau reboot, Ubuntu se tu mo."
        Write-Warn "Tao username + password cho Linux (vi du: ros / ros)."
        Write-Warn "Sau do chay lai script nay tu PowerShell Admin."
        Write-Warn ""
        Read-Host "Nhan Enter de reboot ngay bay gio, hoac Ctrl+C de reboot sau"
        Restart-Computer -Force
    }
}

# ============================================================
# Docker Desktop
# ============================================================
function Install-Docker {
    if ($SkipDocker) { Write-Info "Skip Docker."; return }
    Write-Banner "Cai Dat Docker Desktop"
    
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        $ver = docker --version 2>&1
        Write-Info "Docker da co san: $ver"
    } else {
        Write-Step "Dang tai Docker Desktop..."
        $installer = "$env:TEMP\DockerDesktopInstaller.exe"
        Invoke-WebRequest -Uri $DOCKER_URL -OutFile $installer -UseBasicParsing
        
        Write-Step "Cai dat Docker Desktop (silent)..."
        Start-Process -FilePath $installer -ArgumentList "install", "--quiet", "--accept-license", "--installation-dir=C:\Program Files\Docker\Docker" -Wait -NoNewWindow
        
        Write-Info "Docker Desktop da cai dat."
        
        # Enable WSL2 integration
        Write-Step "Enabling WSL2 integration..."
        & "$env:ProgramFiles\Docker\Docker\DockerCli.exe" -SwitchDaemon 2>$null
    }
    
    Write-Warn "Sau khi Docker Desktop khoi dong, vao Settings:"
    Write-Warn "  1. General -> Tich 'Use WSL 2 based engine'"
    Write-Warn "  2. Resources -> WSL Integration -> Bat 'Ubuntu-22.04'"
    Write-Warn "  3. Apply & Restart Docker Desktop"
    Write-Warn ""
    Write-Info "Khoi dong Docker Desktop..."
    Start-Process "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
}

# ============================================================
# VcXsrv (X11 Server cho RTAB-Map GUI)
# ============================================================
function Install-XServer {
    if ($SkipXServer) { Write-Info "Skip XServer."; return }
    Write-Banner "Cai Dat VcXsrv (X11 Server)"
    
    $vcxPath = "$env:ProgramFiles\VcXsrv\vcxsrv.exe"
    if (Test-Path $vcxPath) {
        Write-Info "VcXsrv da co san."
    } else {
        Write-Step "Dang tai VcXsrv..."
        Invoke-WebRequest -Uri $VCXSRV_URL -OutFile $VCXSRV_EXE -UseBasicParsing
        
        Write-Step "Cai dat VcXsrv (silent)..."
        Start-Process -FilePath $VCXSRV_EXE -ArgumentList "/S" -Wait -NoNewWindow
        Write-Info "VcXsrv installed."
    }
    
    # Generate XLaunch config
    $xlaunchConfig = @"
<?xml version="1.0"?>
<XLaunch xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <WindowMode>Multiple</WindowMode>
  <ClientMode>NoClient</ClientMode>
  <Display>0</Display>
  <ExtraParams>-ac</ExtraParams>
  <Clipboard>True</Clipboard>
  <PrimarySelection>True</PrimarySelection>
  <NativeOpengl>True</NativeOpengl>
  <AccessControl>False</AccessControl>
</XLaunch>
"@
    
    $configDir = "$env:APPDATA\Xming"
    if (-not (Test-Path $configDir)) { New-Item -ItemType Directory -Path $configDir -Force | Out-Null }
    Set-Content -Path "$configDir\XLaunch.xml" -Value $xlaunchConfig -Force
    
    Write-Step "Khoi dong VcXsrv..."
    $xlaunchExe = "$env:ProgramFiles\VcXsrv\xlaunch.exe"
    if (Test-Path $xlaunchExe) {
        Start-Process -FilePath $xlaunchExe -ArgumentList "-run", "$configDir\XLaunch.xml"
    }
    
    # Firewall rule
    Write-Step "Mo firewall cho VcXsrv..."
    New-NetFirewallRule -DisplayName "VcXsrv X11" -Direction Inbound -Program "$env:ProgramFiles\VcXsrv\vcxsrv.exe" -Action Allow -ErrorAction SilentlyContinue | Out-Null
    
    Write-Info "VcXsrv da duoc cau hinh. Icon X trang o system tray."
}

# ============================================================
# usbipd-win
# ============================================================
function Install-Usbipd {
    if ($SkipUsbipd) { Write-Info "Skip usbipd."; return }
    Write-Banner "Cai Dat usbipd-win (USB Passthrough)"
    
    if (Get-Command usbipd -ErrorAction SilentlyContinue) {
        Write-Info "usbipd da co san."
        usbipd version 2>&1 | ForEach-Object { Write-Info $_ }
    } else {
        Write-Step "Cai dat usbipd-win..."
        winget install usbipd --accept-source-agreements --accept-package-agreements 2>&1 | ForEach-Object { Write-Info $_ }
    }
}

# ============================================================
# Attach cameras
# ============================================================
function Attach-Cameras {
    Write-Banner "Gan USB Camera vao WSL2"
    Write-Info "Dang liet ke USB devices..."
    
    $cameras = usbipd list 2>&1 | Select-String -Pattern "video|camera|Lenovo|webcam" -SimpleMatch
    if (-not $cameras) {
        Write-Warn "Khong tim thay camera USB nao."
        Write-Info "Dam bao 2 camera da cam vao may."
        usbipd list 2>&1 | ForEach-Object { Write-Info $_ }
        return
    }
    
    usbipd list 2>&1 | ForEach-Object { Write-Info $_ }
    
    Write-Warn "`nDang attach TAT CA camera vao WSL2..."
    $lines = usbipd list 2>&1
    foreach ($line in $lines) {
        if ($line -match '^\s*(\d+-\d+)\s') {
            $busid = $matches[1]
            Write-Info "Attaching BUSID $busid ..."
            usbipd bind --busid $busid 2>&1 | Out-Null
            usbipd attach --wsl --busid $busid 2>&1 | ForEach-Object { Write-Info $_ }
        }
    }
    
    Write-Info "Kiem tra camera trong WSL2:"
    wsl ls /dev/video* 2>&1 | ForEach-Object { Write-Info $_ }
}

# ============================================================
# Setup WSL2 environment
# ============================================================
function Setup-WSL {
    Write-Banner "Cau Hinh Moi Truong WSL2"
    
    Write-Step "Cai git + cac tools can thiet trong WSL2..."
    wsl bash -c "sudo apt-get update -qq && sudo apt-get install -y -qq git v4l-utils usbutils" 2>&1 | ForEach-Object { Write-Info $_ }
    
    Write-Step "Cau hinh DISPLAY cho X11..."
    $wslIp = (wsl bash -c "ip route show | grep -i default | awk '{print \$3}'") 2>$null
    if (-not $wslIp) { $wslIp = (wsl bash -c "cat /etc/resolv.conf | grep nameserver | awk '{print \$2}'") 2>$null }
    if ($wslIp) {
        wsl bash -c "echo 'export DISPLAY=${wslIp}:0' >> ~/.bashrc"
        wsl bash -c "echo 'export LIBGL_ALWAYS_INDIRECT=1' >> ~/.bashrc"
        wsl bash -c "echo 'export QT_X11_NO_MITSHM=1' >> ~/.bashrc"
        Write-Info "DISPLAY set to: ${wslIp}:0"
    }
    
    Write-Step "Clone Stereo_ROS2 repo..."
    wsl bash -c "if [ -d '${WSL_REPO_DIR}' ]; then echo 'Repo already exists, pulling...'; cd ${WSL_REPO_DIR} && git pull; else git clone ${REPO_URL} ${WSL_REPO_DIR}; fi" 2>&1 | ForEach-Object { Write-Info $_ }
    
    # Also copy from Windows to WSL if repo exists locally
    if (Test-Path $REPO_DIR) {
        Write-Info "Copying local repo to WSL2..."
        wsl bash -c "cp -r /mnt/c/Users/${env:USERNAME}/Stereo_ROS2 ${WSL_REPO_DIR} 2>/dev/null || true"
    }
}

# ============================================================
# Build Docker
# ============================================================
function Build-Docker {
    if ($SkipBuild) { Write-Info "Skip Docker build."; return }
    Write-Banner "Build Docker Image (10-20 phut)"
    
    Write-Step "Source WSL2, build docker..."
    wsl bash -c "cd ${WSL_REPO_DIR} && docker build -t stereo_ros2:latest ." 2>&1 | ForEach-Object { Write-Info $_ }
    
    Write-Step "Kiem tra Docker image..."
    wsl bash -c "docker images | grep stereo" 2>&1 | ForEach-Object { Write-Info $_ }
}

# ============================================================
# Run check
# ============================================================
function Check-Environment {
    Write-Banner "Kiem Tra Moi Truong Hoan Chinh"
    
    Write-Step "Check WSL:"
    wsl -l -v 2>&1 | ForEach-Object { Write-Info $_ }
    
    Write-Step "Check Docker:"
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        docker --version 2>&1 | ForEach-Object { Write-Info $_ }
    }

    Write-Step "Check usbipd:"
    usbipd version 2>&1 | ForEach-Object { Write-Info $_ }

    Write-Step "Check camera USB:"
    usbipd list 2>&1 | ForEach-Object { Write-Info $_ }
    
    Write-Step "Check camera trong WSL2:"
    wsl ls -la /dev/video* 2>&1 | ForEach-Object { Write-Info $_ }
    
    Write-Step "Verify Docker container:"
    wsl bash -c "cd ${WSL_REPO_DIR} && docker compose run --rm stereo check 2>&1 || true" | ForEach-Object { Write-Info $_ }
}

# ============================================================
# Main
# ============================================================
function Main {
    Write-Banner "Stereo_ROS2 - Windows PoC Auto-Setup"
    Write-Info "Script nay se cai dat: WSL2 + Docker + VcXsrv + usbipd + build Docker image"
    Write-Info "Thoi gian uoc tinh: 30-60 phut (tuy toc do mang)"
    Write-Info "MAY SE REBOOT giua chung - chay lai script sau reboot."
    
    Test-Admin
    Test-System

    if ($CheckOnly) {
        Check-Environment
        return
    }

    if ($AttachCameras) {
        Attach-Cameras
        return
    }

    if ($CloneOnly) {
        Setup-WSL
        return
    }

    Install-WSL2           # May reboot o day
    Install-Docker
    Install-Usbipd
    Install-XServer
    Setup-WSL
    Build-Docker
    Attach-Cameras

    Write-Banner "HOAN TAT!"
    Write-Host ""
    Write-Host "========================================" -ForegroundColor $GREEN
    Write-Host "  Stereo_ROS2 PoC da san sang!" -ForegroundColor $GREEN
    Write-Host "========================================" -ForegroundColor $GREEN
    Write-Host ""
    Write-Host "Cac lenh trong WSL2 terminal (Ubuntu):" -ForegroundColor $WHITE
    Write-Host "  cd ~/Stereo_ROS2" -ForegroundColor $CYAN
    Write-Host "  ./run_stereo.sh scan            # Scan camera" -ForegroundColor $CYAN
    Write-Host "  LEFT_INDEX=6 RIGHT_INDEX=2 ./run_stereo.sh map  # Start mapping" -ForegroundColor $CYAN
    Write-Host "  ./run_stereo.sh bash            # Mo shell trong container" -ForegroundColor $CYAN
    Write-Host "  ./run_stereo.sh check           # Kiem tra moi truong" -ForegroundColor $CYAN
    Write-Host ""
    Write-Host "Outputs: ~/Stereo_ROS2/exports/ (meshes, point clouds)" -ForegroundColor $YELLOW
    Write-Host ""

    # Ask to reboot if Docker needs it
    $reboot = Read-Host "Can reboot de Docker nhan WSL2? [y/N]"
    if ($reboot -eq "y" -or $reboot -eq "Y") {
        Restart-Computer -Force
    }
}

Main
