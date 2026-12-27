// Прогоняет модель глубины через указанную libonnxruntime.so с теми же настройками, что DepthEstimator.kt.
// run_model <lib.so> <model> <threads> <width> <height> <input.f32> <output.f32> [повторы]
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "onnxruntime_c_api.h"

static const OrtApi* api;
static void ok(OrtStatus* status) {
  if (status) {
    fprintf(stderr, "ORT: %s\n", api->GetErrorMessage(status));
    exit(1);
  }
}
static double now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static long peak_kb(void) {
  char line[256];
  long kb = 0;
  FILE* f = fopen("/proc/self/status", "r");
  while (f && fgets(line, sizeof line, f)) sscanf(line, "VmHWM: %ld", &kb);
  if (f) fclose(f);
  return kb;
}

int main(int argc, char** argv) {
  if (argc < 8) return 2;
  void* lib = dlopen(argv[1], RTLD_NOW);
  if (!lib) {
    fprintf(stderr, "%s\n", dlerror());
    return 1;
  }
  const OrtApiBase* base = ((const OrtApiBase* (*)(void))dlsym(lib, "OrtGetApiBase"))();
  api = base->GetApi(23);
  int64_t shape[] = {1, 3, atoi(argv[5]), atoi(argv[4])};
  size_t count = 3 * shape[2] * shape[3];
  float* input = malloc(count * 4);
  FILE* f = fopen(argv[6], "rb");
  if (!f || fread(input, 4, count, f) != count) return 3;
  fclose(f);

  OrtEnv* env;
  OrtSessionOptions* options;
  OrtSession* session;
  OrtMemoryInfo* memory;
  OrtValue* tensor;
  ok(api->CreateEnv(ORT_LOGGING_LEVEL_WARNING, "check", &env));
  ok(api->CreateSessionOptions(&options));
  ok(api->DisableCpuMemArena(options));
  ok(api->DisableMemPattern(options));
  ok(api->SetIntraOpNumThreads(options, atoi(argv[3])));
  double start = now();
  ok(api->CreateSession(env, argv[2], options, &session));
  double loaded = now();
  ok(api->CreateCpuMemoryInfo(OrtDeviceAllocator, OrtMemTypeDefault, &memory));
  ok(api->CreateTensorWithDataAsOrtValue(memory, input, count * 4, shape, 4,
                                         ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &tensor));
  const char* in[] = {"pixel_values"};
  const char* out[] = {"predicted_depth"};
  int runs = argc > 8 ? atoi(argv[8]) : 1;
  double best = 1e18;
  OrtValue* result = NULL;
  for (int i = 0; i < runs; i++) {
    if (result) api->ReleaseValue(result);
    result = NULL;
    double t = now();
    ok(api->Run(session, NULL, in, (const OrtValue* const*)&tensor, 1, out, 1, &result));
    t = now() - t;
    if (t < best) best = t;
  }
  OrtTensorTypeAndShapeInfo* info;
  size_t size;
  float* values;
  ok(api->GetTensorTypeAndShape(result, &info));
  ok(api->GetTensorShapeElementCount(info, &size));
  ok(api->GetTensorMutableData(result, (void**)&values));
  f = fopen(argv[7], "wb");
  if (!f || fwrite(values, 4, size, f) != size) return 4;
  fclose(f);
  printf("%s load %.0f ms, run %.0f ms, peak %ld MB\n", base->GetVersionString(), loaded - start, best, peak_kb() / 1024);
  return 0;
}
