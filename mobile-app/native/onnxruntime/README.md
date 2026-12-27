# Свой ONNX Runtime

Карты глубины на телефоне считает ONNX Runtime 1.23.2, собранный только с операциями нашей модели
(`ops.config`): 3 МБ вместо 19. Официальная библиотека из Maven приложению не нужна.

Урезанная сборка (`--minimal_build`) открывает только модели `.ort`, а не `.onnx`.

## Что куда

| Файл из сборки | Место в `mobile-app/modules/comic-native/android/` |
| --- | --- |
| `libonnxruntime.so` | `src/main/jniLibs/arm64-v8a/` |
| `libonnxruntime4j_jni.so` | `src/main/jniLibs/arm64-v8a/` |
| `onnxruntime.jar` | `libs/` |

Все три файла — всегда из одной сборки. JNI-часть своя, потому что готовой нужен NNAPI, а его здесь нет:
с ней библиотека не загрузилась бы.

## Сборка

В GitHub Actions: Actions → «ONNX Runtime» → Run workflow, готовое — в артефакте `onnxruntime-android`.
Workflow — `.github/workflows/onnxruntime.yml`; ему нужны только он сам и эта папка.

На ПК, в том числе в Git Bash на Windows: `ANDROID_HOME`, `ANDROID_NDK` (27.1.12297006), `JAVA_HOME` (17),
пакеты из `requirements.txt`, затем `bash build.sh <рабочая папка>`. Путь к рабочей папке нужен короткий.

`check.py` в конце сборки проверяет выравнивание под страницы 16 КБ, архитектуру и символы и печатает SHA-256.

## Модель

Нужны `onnxruntime==1.23.2` и `onnx`. Из `depth-anything-v2-small-int8.onnx` (релиз `v1`):

```
python -m onnxruntime.tools.convert_onnx_models_to_ort depth-anything-v2-small-int8.onnx \
  --output_dir out --optimization_style Fixed --enable_type_reduction --target_platform arm
```

Рядом с моделью появится список операций — это новый `ops.config`. Новая модель — новый тег релиза, а её
размер и SHA-256 — в `src/config/depthModel.ts`. Изменились операции — нужна и новая сборка библиотеки.

## Сверка карт

После любой новой сборки или модели сравни карты с прежними на настоящих страницах:

```
$ANDROID_NDK/toolchains/llvm/prebuilt/<система>/bin/clang --target=aarch64-linux-android24 -O2 \
  -I <рабочая папка>/src/include/onnxruntime/core/session run_model.c -o run_model
python compare.py run_model <старая .so> <старая модель> <новая .so> <новая модель> <страницы…>
```

Страницы комиксов в GitHub не клади: сверка идёт только на своём ПК и телефоне.
