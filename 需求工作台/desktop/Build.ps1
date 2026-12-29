param([switch]$AppOnly)

$ErrorActionPreference = 'Stop'

$dir = Join-Path $PSScriptRoot 'build'

[IO.Directory]::CreateDirectory($dir) | Out-Null

Add-Type -AssemblyName System.IO.Compression.FileSystem

Add-Type -AssemblyName System.Drawing

$nuget = Join-Path $PSScriptRoot '..\..\environment\build\webview2.zip'

if (!(Test-Path -LiteralPath $nuget)) {throw 'Missing environment/build/webview2.zip'}

if ((Get-FileHash -LiteralPath $nuget).Hash -ne 'CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B'){ throw 'WebView2 package verification failed' }

$zip = [IO.Compression.ZipFile]::OpenRead($nuget)

try {

    $map=@{

        'lib/net462/Microsoft.Web.WebView2.Core.dll'='Microsoft.Web.WebView2.Core.dll'

        'lib/net462/Microsoft.Web.WebView2.WinForms.dll'='Microsoft.Web.WebView2.WinForms.dll'

        'build/native/x64/WebView2Loader.dll'='WebView2Loader.dll'

        'LICENSE.txt'='WebView2License.txt'

    }

    foreach ($name in $map.Keys) {

        [IO.Compression.ZipFileExtensions]::ExtractToFile($zip.GetEntry($name),(Join-Path $dir $map[$name]),$true)

    }

} finally { $zip.Dispose() }



# Multi-resolution Windows icon using the two polygons in the workbench logo.

$images = @()

foreach ($size in 16,24,32,48,64,128,256){

    $bmp=[Drawing.Bitmap]::new($size,$size)

    $g=[Drawing.Graphics]::FromImage($bmp)

    $g.SmoothingMode='AntiAlias'

    $g.ScaleTransform($size/36,$size/36)

    foreach ($part in @(@{color='#385de9';p='18,1.2 34,10.4 26,15 18,10.4 10,15 10,24.2 18,28.8 26,24.2 26,20 18,24.6 14,22.3 14,17.7 22,13.1 34,20 34,28 18,36 2,26.8 2,10.4'},@{color='#173aac';p='2,10.4 10,15 10,24.2 18,28.8 18,36 2,26.8'})){

        $brush=[Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($part.color))

        [Drawing.PointF[]]$pts=foreach ($pair in $part.p.Split(' ')){ $coords=$pair.Split(',');[Drawing.PointF]::new([single]$coords[0],[single]$coords[1]) }

        $g.FillPolygon($brush,$pts)

        $brush.Dispose()

    }

    $ms=[IO.MemoryStream]::new()

    $bmp.Save($ms,[Drawing.Imaging.ImageFormat]::Png)

    $images+=@{size=$size;bytes=$ms.ToArray()}

    $ms.Dispose();$g.Dispose();$bmp.Dispose()

}

$w=[IO.BinaryWriter]::new([IO.File]::Create((Join-Path $dir 'studio.ico')))

try{

    $w.Write([int16]0);$w.Write([int16]1);$w.Write([int16]$images.Count)

    $offset=6+16*$images.Count

    foreach ($img in $images){

        $w.Write([byte]($img.size % 256));$w.Write([byte]($img.size % 256))

        $w.Write([int16]0);$w.Write([int16]1);$w.Write([int16]32)

        $w.Write([int]$img.bytes.Length);$w.Write([int]$offset)

        $offset+=$img.bytes.Length

    }

    foreach ($img in $images){$w.Write($img.bytes)}

}finally{$w.Dispose()}



$py=$env:SCA_TEAM_BUILD_PYTHON

if (!$py) { $py=Join-Path $PSScriptRoot '..\..\.venv-sca\Scripts\python.exe' }

if (!(Test-Path -LiteralPath $py)) {throw 'Use the rebuild command in project root first.'}

$script=Join-Path $PSScriptRoot 'package.py'

if ($AppOnly) { & $py -B $script --app-only } else { & $py -B $script }

if ($LASTEXITCODE -ne 0){throw 'Desktop package failed'}

