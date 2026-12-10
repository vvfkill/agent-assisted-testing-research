# Pilot v2 connectivity check (pre-instrumentation)

Three attempts failed because the execution environment could not connect to Ollama at 127.0.0.1:11434. Raw error records are retained. The failure path did not propagate usage for two of three methods, so aggregate call/token counts in this directory are incomplete and must not be used as experimental results. The attempt was excluded from Pilot v2; corrected instrumentation is included in the next commit. No generation or content metrics were obtained.
