// The effect chain of src/dsp.py, sample for sample the same once a setting has settled.
#pragma once

#include <vector>

#include "engine.h"

namespace sloreba {

struct Biquad {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0;
    double z[2][2] = {};

    void clear() { z[0][0] = z[0][1] = z[1][0] = z[1][1] = 0; }
    void lowShelf(int sampleRate, double hz, double db);
    void lowPass(int sampleRate, double hz);
    void highPass(int sampleRate, double hz);
    void run(float *x, int n, int channel);

private:
    void set(double nb0, double nb1, double nb2, double a0, double na1, double na2);
};

// Freeverb, as JUCE and so the computer's version have it. Gives only the echo, for one block.
class Reverb {
public:
    explicit Reverb(int sampleRate);
    void run(const float *l, const float *r, float *wetL, float *wetR, int n);
    void clear();

private:
    struct Line {
        std::vector<float> buffer;
        int at = 0;
        float store = 0;
    };
    void side(Line *combs, Line *passes, const float *in, float *out, int n);
    Line combs_[2][8], passes_[2][4];
    std::vector<float> in_;
};

// Peaks never go over the ceiling, and the volume only ever moves in ramps.
class Limiter {
public:
    explicit Limiter(int sampleRate);
    void run(float *l, float *r, int n);
    void clear();
    int delay() const { return delay_; }

private:
    int delay_;
    std::vector<float> lineL_, lineR_, box_, least_;
    std::vector<int64_t> when_;
    std::vector<float> joined_;
    int at_ = 0, head_ = 0, size_ = 0;
    int64_t n_ = 0;
    int loudFor_ = 0;                            // samples until nothing loud is inside any more
    double sum_;
    float env_ = 1, release_;
};

class Effects {
public:
    explicit Effects(int sampleRate);
    void set(const Params &p, bool now);         // now: without gliding there
    void run(float *l, float *r, int n);
    void clear();
    int delay() const { return limiter_.delay(); }
    bool idle() const;
    bool rings() const { return wet_ > 0 || wetTo_ > 0; }

private:
    void block(float *l, float *r, int n);

    int sampleRate_;
    float smooth_;
    double turn_, phase_ = 0;
    Biquad bass_, under_[2], phoneLow_, phoneHigh_;
    Reverb reverb_;
    Limiter limiter_;
    double bassDb_ = 0, bassTo_ = 0;
    float before_ = 1, beforeTo_ = 1, wet_ = 0, wetTo_ = 0;
    float underMix_ = 0, underTo_ = 0, phoneMix_ = 0, phoneTo_ = 0, panMix_ = 0, panTo_ = 0;
};

}  // namespace sloreba
