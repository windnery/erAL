param(
    [string]$GradlePath,
    [string]$PythonPath
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$tools = Join-Path $project 'build/android-tools'

# 优先使用已经配置的开发环境，也支持仓库 build 目录中的便携工具。
if (-not $env:JAVA_HOME -and (Test-Path (Join-Path $tools 'jdk'))) {
    $jdk = Get-ChildItem (Join-Path $tools 'jdk') -Directory | Select-Object -First 1
    if ($jdk) { $env:JAVA_HOME = $jdk.FullName }
}
if (-not $env:ANDROID_HOME -and (Test-Path (Join-Path $tools 'sdk/platforms/android-35'))) {
    $env:ANDROID_HOME = Join-Path $tools 'sdk'
}
if (-not $GradlePath) {
    $portableGradle = Join-Path $tools 'gradle/gradle-8.9/bin/gradle.bat'
    if (Test-Path $portableGradle) {
        $GradlePath = $portableGradle
    } else {
        $GradlePath = (Get-Command gradle -ErrorAction Stop).Source
    }
}
if ($PythonPath) { $env:ERAL_BUILD_PYTHON = (Resolve-Path -LiteralPath $PythonPath).Path }
if (-not $env:ERAL_BUILD_PYTHON -and (Test-Path 'D:/Miniconda/envs/eral/python.exe')) {
    $env:ERAL_BUILD_PYTHON = 'D:/Miniconda/envs/eral/python.exe'
}
if (-not $env:GRADLE_USER_HOME -and (Test-Path $tools)) {
    $env:GRADLE_USER_HOME = (New-Item -ItemType Directory -Force (Join-Path $tools 'gradle-user')).FullName
}
if (-not $env:ANDROID_USER_HOME -and (Test-Path $tools)) {
    $env:ANDROID_USER_HOME = (New-Item -ItemType Directory -Force (Join-Path $tools 'android-user')).FullName
}

# Windows 上首次构建的 Gradle 转换缓存采用单工作线程，避免并发移动失败。
& $GradlePath -p $PSScriptRoot --no-daemon --no-watch-fs --max-workers=1 --console=plain :app:assembleDebug
if ($LASTEXITCODE -ne 0) { throw "Android 构建失败，Gradle 退出码 $LASTEXITCODE" }

$apk = Join-Path $PSScriptRoot 'app/build/outputs/apk/debug/app-debug.apk'
if (-not (Test-Path -LiteralPath $apk)) { throw "未找到构建生成的 APK：$apk" }
$dist = New-Item -ItemType Directory -Force (Join-Path $project 'dist')
$target = Join-Path $dist.FullName 'erAL-android-alpha-debug.apk'
Copy-Item -LiteralPath $apk -Destination $target -Force
Write-Output "Android 测试 APK：$target"
