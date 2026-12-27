#!/usr/bin/env bash
# Свой ONNX Runtime для comic-native: только arm64 и только операции из ops.config.
#   build.sh <рабочая папка>
# Готовое — в <рабочая папка>/out. Нужны ANDROID_HOME, ANDROID_NDK, JAVA_HOME (17) и пакеты Python
# из requirements.txt. Работает в Linux (GitHub Actions) и в Git Bash на Windows.
set -euo pipefail

TAG=v1.23.2
COMMIT=a83fc4d58cb48eb68890dd689f94f28288cf2278
API=24

native() { if command -v cygpath >/dev/null; then cygpath -m "$1"; else echo "$1"; fi; }
here=$(native "$(cd "$(dirname "$0")" && pwd)")
mkdir -p "$1"
work=$(native "$(cd "$1" && pwd)")
sdk=$(native "$ANDROID_HOME")
ndk=$(native "$ANDROID_NDK")
java=$(native "$JAVA_HOME")
src=$work/src
build=$work/build
out=$work/out
clang=$(ls "$ndk"/toolchains/llvm/prebuilt/*/bin/clang* | grep -E '/clang(\.exe)?$')

if [ ! -d "$src" ]; then
  git clone --depth 1 --branch "$TAG" https://github.com/microsoft/onnxruntime "$src"
fi
# Метку можно переставить, коммит — нет.
test "$(git -C "$src" rev-parse HEAD)" = "$COMMIT"

rm -rf "$work/java" "$out"
mkdir -p "$work/java/classes" "$work/java/headers" "$out"

# Пути сборочной машины в библиотеку не попадают.
export CFLAGS="-ffile-prefix-map=$work=ort" CXXFLAGS="-ffile-prefix-map=$work=ort"
python "$src/tools/ci_build/build.py" --build_dir "$build" --config Release --update --build \
  --target onnxruntime --build_shared_lib --skip_tests --skip_submodule_sync --parallel \
  --cmake_generator Ninja --android --android_abi arm64-v8a --android_api "$API" \
  --android_sdk_path "$sdk" --android_ndk_path "$ndk" \
  --minimal_build --disable_ml_ops \
  --include_ops_by_config "$here/ops.config" --enable_reduced_operator_type_support
cp "$build/Release/libonnxruntime.so" "$out/"

# Готовая JNI-часть из Maven не подходит: ей нужен NNAPI, которого в этой библиотеке нет.
cd "$src/java"
"$java/bin/javac" --release 8 -Xlint:-options -encoding UTF-8 \
  -h "$work/java/headers" -d "$work/java/classes" \
  $(find src/main/java src/main/android -name '*.java')
"$java/bin/jar" --create --no-manifest --date=2025-01-01T00:00:00Z \
  --file "$out/onnxruntime.jar" -C "$work/java/classes" ai
"$clang" --target=aarch64-linux-android$API -std=c11 -O2 -fPIC -fvisibility=hidden \
  -fstack-protector-strong -ffunction-sections -fdata-sections -shared -s \
  -Wl,--gc-sections -Wl,-z,defs -Wl,-z,relro -Wl,-z,now -Wl,-z,max-page-size=16384 \
  -Wl,-soname,libonnxruntime4j_jni.so \
  -I "$src/include" -I "$src/include/onnxruntime/core/session" \
  -I "$build/Release" -I "$work/java/headers" \
  $(ls src/main/native/*.c | grep -v Training) \
  -L "$out" -lonnxruntime -o "$out/libonnxruntime4j_jni.so"

python -I "$here/check.py" "$out"
