CXX ?= c++
CXXFLAGS ?= -O2 -Wall -Wextra -Wpedantic
nemo-diarize: main.cpp include/nemo_speech/diar.h include/nemo_speech/asr.h
	$(CXX) $(CXXFLAGS) -std=c++17 -Iinclude main.cpp -ldl -o $@
test: nemo-diarize
	python3 tests/smoke.py
clean:
	rm -f nemo-diarize
.PHONY: clean test
