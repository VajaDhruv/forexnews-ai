@echo off
setlocal
set SDK=%LOCALAPPDATA%\Android\Sdk
set BT=%SDK%\build-tools\36.0.0
set PLAT=%SDK%\platforms\android-34\android.jar
set OUT=android_app\build
set APK_DIR=app\static\downloads

if not exist "%PLAT%" (
  echo Android SDK platform android-34 not found at %PLAT%
  exit /b 1
)

if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%\obj"
mkdir "%OUT%\dex"
mkdir "%APK_DIR%"

"%BT%\aapt2.exe" link -o "%OUT%\unaligned.apk" --manifest android_app\AndroidManifest.xml -I "%PLAT%" --java "%OUT%\obj" --auto-add-overlay
if errorlevel 1 exit /b 1

javac -source 8 -target 8 -classpath "%PLAT%" -d "%OUT%\obj" android_app\src\com\forexnews\ai\MainActivity.java "%OUT%\obj\com\forexnews\ai\R.java"
if errorlevel 1 exit /b 1

jar cf "%OUT%\classes.jar" -C "%OUT%\obj" .
if errorlevel 1 exit /b 1

call "%BT%\d8.bat" --min-api 24 --lib "%PLAT%" --output "%OUT%\dex" "%OUT%\classes.jar"
if errorlevel 1 exit /b 1

python -c "import zipfile; z=zipfile.ZipFile(r'%OUT%\unaligned.apk','a'); z.write(r'%OUT%\dex\classes.dex','classes.dex'); z.close()"
if errorlevel 1 exit /b 1

"%BT%\zipalign.exe" -f 4 "%OUT%\unaligned.apk" "%OUT%\aligned.apk"
if errorlevel 1 exit /b 1

if not exist "android_app\debug.keystore" (
  keytool -genkeypair -v -keystore android_app\debug.keystore -storepass android -alias androiddebugkey -keypass android -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=ForexNewsAI,O=BTechIT,C=IN"
)

call "%BT%\apksigner.bat" sign --ks android_app\debug.keystore --ks-pass pass:android --key-pass pass:android --out "%APK_DIR%\ForexNewsAI.apk" "%OUT%\aligned.apk"
if errorlevel 1 exit /b 1

echo SUCCESS: Built %APK_DIR%\ForexNewsAI.apk
