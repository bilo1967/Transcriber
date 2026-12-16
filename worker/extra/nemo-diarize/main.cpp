// Standalone Linux CLI for the NeMo-Speech.cpp C ABI.
#include "nemo_speech/diar.h"
#include <dlfcn.h>
#include <sys/wait.h>
#include <unistd.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

struct API {
    void* handle;
    std::string library_path;
#define FN(name) decltype(&nemo_speech_diar_##name) name
    FN(create); FN(destroy); FN(num_speakers); FN(seconds_per_frame);
    FN(offline_f32); FN(stream_open); FN(stream_push_f32); FN(stream_finish);
    FN(stream_close); FN(frame_count); FN(frame_probs_start); FN(frame_probs);
#undef FN
    decltype(&nemo_speech_asr_last_error) error;
    explicit API(const std::string& path) : library_path(path) {
        handle = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
        if (!handle) throw std::runtime_error("Cannot load library " + path + ": " + dlerror());
        try {
#define LOAD(name) name = reinterpret_cast<decltype(name)>(symbol("nemo_speech_diar_" #name))
            LOAD(create); LOAD(destroy); LOAD(num_speakers); LOAD(seconds_per_frame);
            LOAD(offline_f32); LOAD(stream_open); LOAD(stream_push_f32); LOAD(stream_finish);
            LOAD(stream_close); LOAD(frame_count); LOAD(frame_probs_start); LOAD(frame_probs);
#undef LOAD
            error = reinterpret_cast<decltype(error)>(symbol("nemo_speech_asr_last_error"));
        } catch (...) { dlclose(handle); throw; }
    }
    void* symbol(const char* name) {
        void* p = dlsym(handle, name);
        if (!p) throw std::runtime_error("Library " + library_path + " does not export " + name +
            "; use libnemo_speech_asr_c.so (the NeMo C ABI library)");
        return p;
    }
    void check(nemo_speech_asr_status status) {
        if (status) { const char* e = error(); throw std::runtime_error(e ? e : "NeMo failure"); }
    }
    ~API() { dlclose(handle); }
};

// execvp receives separate arguments, so filenames are never shell commands.
std::vector<float> decode(const std::string& path) {
    int fd[2];
    if (pipe(fd)) throw std::runtime_error("pipe failed");
    pid_t pid = fork();
    if (pid < 0) { close(fd[0]); close(fd[1]); throw std::runtime_error("fork failed"); }
    if (!pid) {
        close(fd[0]);
        if (dup2(fd[1], STDOUT_FILENO) < 0) _exit(126);
        close(fd[1]);
        execlp("ffmpeg", "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
               "-i", path.c_str(), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1", (char*)nullptr);
        _exit(127);
    }
    close(fd[1]);
    FILE* pipefile = fdopen(fd[0], "rb");
    std::vector<float> audio;
    bool failed = !pipefile;
    if (pipefile) {
        try {
            float block[16384]; size_t n;
            while ((n = fread(block, sizeof(float), 16384, pipefile))) audio.insert(audio.end(), block, block+n);
            failed = ferror(pipefile);
        } catch (...) { fclose(pipefile); int s; while (waitpid(pid, &s, 0)<0 && errno==EINTR) {} throw; }
        fclose(pipefile);
    } else close(fd[0]);
    int status = 0;
    pid_t waited; do { waited = waitpid(pid, &status, 0); } while (waited<0 && errno==EINTR);
    if (failed || waited<0 || !WIFEXITED(status) || WEXITSTATUS(status)) throw std::runtime_error("ffmpeg decoding failed");
    if (audio.empty()) throw std::runtime_error("Empty audio");
    for (float v : audio) if (!std::isfinite(v)) throw std::runtime_error("Non-finite audio");
    return audio;
}

namespace fs = std::filesystem;

std::string environment(const char* name) {
    const char* value = std::getenv(name);
    return value ? value : "";
}

fs::path expand_home(const std::string& value) {
    if (value == "~" || value.rfind("~/", 0) == 0) {
        auto home = environment("HOME");
        if (home.empty()) throw std::runtime_error("HOME is required to expand ~");
        return value == "~" ? fs::path(home) : fs::path(home) / value.substr(2);
    }
    return value;
}

// Follow the upstream cache layout without pinning a Hugging Face revision.
// A single matching Q8_0 artifact is selected; ambiguity needs --model.
std::string resolve_model(const std::string& explicit_path, const std::string& preset) {
    if (!explicit_path.empty()) {
        auto path = expand_home(explicit_path);
        if (!fs::is_regular_file(path)) throw std::runtime_error("Model not found: " + path.string());
        return path.string();
    }
    bool v3 = preset == "v3-offline";
    std::string name = v3 ? "Nemotron-3-Diarization" : "diar_streaming_sortformer_4spk-v2";
    std::vector<fs::path> roots;
    auto add_root = [&](const fs::path& path) {
        if (std::find(roots.begin(), roots.end(), path) == roots.end()) roots.push_back(path);
    };
    auto custom = environment("NEMO_SPEECH_MODEL_DIR");
    if (!custom.empty()) add_root(expand_home(custom));
    auto xdg = environment("XDG_CACHE_HOME");
    if (!xdg.empty()) add_root(expand_home(xdg) / "nemo-speech/models");
    auto home = environment("HOME");
    if (!home.empty()) add_root(fs::path(home) / ".cache/nemo-speech/models");
    std::string searched;
    for (const auto& root : roots) {
        auto directory = root / "nvidia" / name;
        searched += "\n  " + directory.string();
        if (!fs::is_directory(directory)) continue;
        std::vector<fs::path> candidates;
        for (const auto& entry : fs::directory_iterator(directory)) {
            if (!entry.is_directory()) continue;
            auto file = entry.path() / (name + ".q8_0.gguf");
            if (fs::is_regular_file(file)) candidates.push_back(file);
        }
        std::sort(candidates.begin(), candidates.end());
        candidates.erase(std::unique(candidates.begin(), candidates.end()), candidates.end());
        if (candidates.size() == 1) return candidates.front().string();
        if (candidates.size() > 1) {
            std::string message = "Multiple cached model revisions; choose --model:";
            for (const auto& file : candidates) message += "\n  " + file.string();
            throw std::runtime_error(message);
        }
    }
    throw std::runtime_error("Default Q8_0 model not found. Use --model or install it in:" + searched);
}

int main(int argc, char** argv) {
    try {
        std::string library="libnemo_speech_asr_c.so", model, input, output, preset="v3-offline", mode="offline";
        int gpu=0; double threshold=.6;
        for (int i=1;i<argc;++i) {
            std::string a=argv[i];
            if (a=="--help" || a=="-h") {
                std::cout << "nemo-diarize [options] AUDIO\n"
                    "  --model PATH                override cached Q8_0 model\n"
                    "  --library PATH              libnemo_speech_asr_c.so path\n"
                    "  --preset v3-offline|v2-offline (default v3-offline)\n"
                    "  --mode offline|chunked      default offline: full attention\n"
                    "                              V3: 5000 encoder frames (~6 min 40 s); limit depends on model\n"
                    "                              use chunked for longer recordings\n"
                    "  --gpu N                     GPU index; -1 CPU (default 0)\n"
                    "  --detect-threshold P        first channel detection (default 0.6)\n"
                    "  -o, --output FILE           JSON file; default stdout\n";
                return 0;
            }
            if (a.size()>1 && a[0]=='-') {
                if (++i==argc) throw std::runtime_error("Missing value for "+a);
                std::string v=argv[i]; size_t used=0;
                if (a=="--library") library=v;
                else if (a=="--model") model=v;
                else if (a=="--preset") preset=v;
                else if (a=="--mode") mode=v;
                else if (a=="--output" || a=="-o") output=v;
                else if (a=="--gpu") { gpu=std::stoi(v,&used); if (used!=v.size() || gpu< -1) throw std::runtime_error("Invalid GPU"); }
                else if (a=="--detect-threshold") { threshold=std::stod(v,&used); if (used!=v.size() || !std::isfinite(threshold) || threshold<=0 || threshold>1) throw std::runtime_error("Invalid threshold"); }
                else throw std::runtime_error("Unknown option: "+a);
            } else { if (!input.empty()) throw std::runtime_error("Only one audio input allowed"); input=a; }
        }
        if (input.empty()) throw std::runtime_error("Provide AUDIO; see --help");
        if (preset!="v3-offline" && preset!="v2-offline") throw std::runtime_error("Invalid preset");
        if (mode!="offline" && mode!="chunked") throw std::runtime_error("Invalid mode");
        model = resolve_model(model, preset);
        // Never allow an output path to overwrite the input, weights or library.
        for (const auto& source : {input,model,library}) {
            char* src=realpath(source.c_str(),nullptr); char* dst=output.empty()?nullptr:realpath(output.c_str(),nullptr);
            bool same=src && dst && std::string(src)==dst; free(src); free(dst);
            if (same) throw std::runtime_error("Output aliases an input file");
        }
        API api(library);
        std::cerr << "Decoding audio at 16000 Hz mono\n";
        auto audio=decode(input);
        nemo_speech_diar_model_config cfg{}; cfg.size=sizeof(cfg); cfg.model_path=model.c_str();
        cfg.gpu=gpu; cfg.preset=preset=="v2-offline" ? "offline" : "v3-offline"; cfg.left_context_frames=-1;
        nemo_speech_diar_model* raw_model=nullptr;
        auto create_status = api.create(&cfg,&raw_model);
        if (create_status) {
            const char* error = api.error();
            throw std::runtime_error("Cannot load model " + model + ": " + (error ? error : "NeMo failure"));
        }
        auto deletemodel=[&](auto* p){api.destroy(p);};
        std::unique_ptr<nemo_speech_diar_model,decltype(deletemodel)> owner(raw_model,deletemodel);
        int channels=api.num_speakers(raw_model); double step=api.seconds_per_frame(raw_model);
        if (channels!=(preset=="v3-offline"?8:4) || !std::isfinite(step) || step<=0) throw std::runtime_error("Model does not match preset/cadence");
        nemo_speech_diar_stream* job=nullptr;
        auto deletejob=[&](auto* p){if(p) api.stream_close(p);};
        std::unique_ptr<nemo_speech_diar_stream,decltype(deletejob)> result(nullptr,deletejob);
        std::vector<float> probabilities;
        int64_t copied=0;
        auto snapshot=[&] {
            int64_t start=api.frame_probs_start(job), end=api.frame_count(job);
            if(start<0 || end<start || start>copied || end<copied || static_cast<uint64_t>(end)>probabilities.max_size()/channels)
                throw std::runtime_error("Invalid or lost probability coverage");
            std::vector<float> tail(static_cast<size_t>(end-start)*channels);
            if (!tail.empty()) api.check(api.frame_probs(job,tail.data(),tail.size()));
            probabilities.resize(static_cast<size_t>(end)*channels);
            std::copy(tail.begin(),tail.end(),probabilities.begin()+start*channels); copied=end;
        };
        std::cerr << "Diarization: " << mode << ", " << preset << '\n';
        if (mode=="offline") {
            auto status=api.offline_f32(raw_model,audio.data(),audio.size(),16000,&job);
            result.reset(job); api.check(status); snapshot();
        } else {
            auto status=api.stream_open(raw_model,&job); result.reset(job); api.check(status);
            for(size_t pos=0;pos<audio.size();pos+=160000) {
                api.check(api.stream_push_f32(job,audio.data()+pos,std::min(size_t(160000),audio.size()-pos),16000));
                snapshot();
                if(pos%960000==0) std::cerr << "Processed " << std::min(pos+160000,audio.size())/16000. << " s\n";
            }
            api.check(api.stream_finish(job)); snapshot();
        }
        if (!copied) throw std::runtime_error("No probabilities returned");
        std::vector<int64_t> first(channels,-1);
        for(int64_t f=0;f<copied;++f) for(int c=0;c<channels;++c) {
            float p=probabilities[f*channels+c];
            if(!std::isfinite(p) || p<0 || p>1) throw std::runtime_error("Invalid probability");
            if(p>=threshold && first[c]<0) first[c]=f;
        }
        // All inference/validation finishes before opening the destination.
        std::ofstream file;
        if(!output.empty() && output!="-") { file.open(output); if(!file) throw std::runtime_error("Cannot open output"); }
        std::ostream& out=file.is_open()?file:std::cout;
        out << std::setprecision(std::numeric_limits<double>::max_digits10);
        out << "{\"schema_version\":1,\"mode\":\""<<mode<<"\",\"preset\":\""<<preset
            <<"\",\"sample_rate\":16000,\"sample_count\":"<<audio.size()<<",\"duration\":"<<audio.size()/16000.
            <<",\"seconds_per_frame\":"<<step<<",\"frame_count\":"<<copied<<",\"channel_capacity\":"<<channels
            <<",\"detect_threshold\":"<<threshold<<",\"channels\":[";
        for(int c=0;c<channels;++c) {
            if(c) out<<',';
            out<<"{\"channel\":"<<c<<",\"first_detected_time\":";
            if(first[c]<0) out<<"null"; else out<<first[c]*step;
            out<<'}';
        }
        out<<"],\"frames\":[\n";
        for(int64_t f=0;f<copied;++f) {
            if(f) out<<",\n";
            out<<"{\"index\":"<<f<<",\"time\":"<<f*step<<",\"probabilities\":[";
            for(int c=0;c<channels;++c) { if(c) out<<','; out<<probabilities[f*channels+c]; }
            out<<"],\"detected_channels\":["; bool comma=false;
            for(int c=0;c<channels;++c) if(first[c]>=0 && first[c]<=f) { if(comma) out<<','; out<<c; comma=true; }
            out<<"]}";
        }
        out<<"\n]}\n"; out.flush(); if(!out) throw std::runtime_error("JSON write failed");
        std::cerr<<"Saved "<<copied<<" frames, cadence "<<step<<" s\n";
    } catch (const std::exception& e) { std::cerr<<"nemo-diarize: "<<e.what()<<'\n'; return 1; }
}
