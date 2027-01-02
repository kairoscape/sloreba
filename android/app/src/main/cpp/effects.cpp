#include "effects.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace sloreba {
namespace {

// The same numbers as in src/dsp.py.
constexpr double kMostBassDb = 15.0, kBassHz = 150.0, kUnderHz = 500.0, kPhoneLowHz = 400.0, kPhoneHighHz = 3400.0;
constexpr float kPhoneDrive = 2.512f, kCeiling = 0.97f;
constexpr double kPanHz = 0.15, kSmoothSeconds = 0.03, kReverbHeadroomDb = 6.0, kStretchHeadroomDb = 2.0,
                 kLiveRoom = 0.65;
constexpr int kBlock = 64;

// Towards a constant goal, a little with every sample. Says whether it is there.
struct Glide {
    float value, goal, k;
    float next() { return value += (goal - value) * k; }
    float end() const { return std::fabs(goal - value) < 1e-5f ? goal : value; }
};

}  // namespace

// --- filters -------------------------------------------------------------------------------
void Biquad::set(double nb0, double nb1, double nb2, double a0, double na1, double na2) {
    b0 = nb0 / a0, b1 = nb1 / a0, b2 = nb2 / a0, a1 = na1 / a0, a2 = na2 / a0;
}

void Biquad::lowShelf(int sampleRate, double hz, double db) {
    const double a = std::pow(10.0, db / 40), w = 2 * M_PI * hz / sampleRate, c = std::cos(w);
    const double s = 2 * std::sqrt(a) * (std::sin(w) / 2 * std::sqrt(2.0));
    set(a * ((a + 1) - (a - 1) * c + s), 2 * a * ((a - 1) - (a + 1) * c), a * ((a + 1) - (a - 1) * c - s),
        (a + 1) + (a - 1) * c + s, -2 * ((a - 1) + (a + 1) * c), (a + 1) + (a - 1) * c - s);
}

void Biquad::lowPass(int sampleRate, double hz) {
    const double w = 2 * M_PI * hz / sampleRate, c = std::cos(w), alpha = std::sin(w) / std::sqrt(2.0);
    set((1 - c) / 2, 1 - c, (1 - c) / 2, 1 + alpha, -2 * c, 1 - alpha);
}

void Biquad::highPass(int sampleRate, double hz) {
    const double w = 2 * M_PI * hz / sampleRate, c = std::cos(w), alpha = std::sin(w) / std::sqrt(2.0);
    set((1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + alpha, -2 * c, 1 - alpha);
}

void Biquad::run(float *x, int n, int channel) {
    double z0 = z[channel][0], z1 = z[channel][1];
    for (int i = 0; i < n; i++) {
        const double in = x[i], out = b0 * in + z0;
        z0 = b1 * in - a1 * out + z1;
        z1 = b2 * in - a2 * out;
        x[i] = static_cast<float>(out);
    }
    z[channel][0] = z0, z[channel][1] = z1;
}

// --- reverb --------------------------------------------------------------------------------
Reverb::Reverb(int sampleRate) : in_(kBlock) {
    constexpr int combs[8] = {1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617}, passes[4] = {556, 441, 341, 225};
    for (int side = 0; side < 2; side++) {
        const auto sized = [&](int n) { return static_cast<size_t>(sampleRate) * (n + side * 23) / 44100; };
        for (int i = 0; i < 8; i++) combs_[side][i].buffer.assign(sized(combs[i]), 0.f);
        for (int i = 0; i < 4; i++) passes_[side][i].buffer.assign(sized(passes[i]), 0.f);
    }
}

void Reverb::clear() {
    const auto wipe = [](Line &x) { std::fill(x.buffer.begin(), x.buffer.end(), 0.f), x.store = 0; };
    for (auto &side : combs_) for (auto &x : side) wipe(x);
    for (auto &side : passes_) for (auto &x : side) wipe(x);
}

void Reverb::side(Line *combs, Line *passes, const float *in, float *out, int n) {
    constexpr float damp = 0.5f * 0.4f, back = 0.7f * 0.28f + 0.7f;
    std::memset(out, 0, sizeof(float) * n);
    for (int c = 0; c < 8; c++) {
        Line &x = combs[c];
        float *buffer = x.buffer.data(), store = x.store;
        const int size = static_cast<int>(x.buffer.size());
        int at = x.at;
        for (int i = 0; i < n; i++) {
            const float y = buffer[at];
            store = y * (1 - damp) + store * damp;
            buffer[at] = in[i] + store * back;
            if (++at == size) at = 0;
            out[i] += y;
        }
        x.at = at, x.store = store;
    }
    for (int p = 0; p < 4; p++) {
        Line &x = passes[p];
        float *buffer = x.buffer.data();
        const int size = static_cast<int>(x.buffer.size());
        int at = x.at;
        for (int i = 0; i < n; i++) {
            const float y = buffer[at], in1 = out[i];
            buffer[at] = in1 + y * 0.5f;
            if (++at == size) at = 0;
            out[i] = y - in1;
        }
        x.at = at;
    }
}

void Reverb::run(const float *l, const float *r, float *wetL, float *wetR, int n) {
    for (int i = 0; i < n; i++) in_[i] = (l[i] + r[i]) * 0.015f;
    side(combs_[0], passes_[0], in_.data(), wetL, n);
    side(combs_[1], passes_[1], in_.data(), wetR, n);
}

// --- limiter -------------------------------------------------------------------------------
Limiter::Limiter(int sampleRate)
    : delay_(std::max(1, static_cast<int>(sampleRate * 0.005))),
      release_(static_cast<float>(1 - std::exp(-1.0 / (0.2 * sampleRate)))) {
    lineL_.resize(delay_), lineR_.resize(delay_), box_.resize(delay_);
    least_.resize(delay_ + 2), when_.resize(delay_ + 2);
    clear();
}

void Limiter::clear() {
    std::fill(lineL_.begin(), lineL_.end(), 0.f);
    std::fill(lineR_.begin(), lineR_.end(), 0.f);
    std::fill(box_.begin(), box_.end(), 1.f);
    sum_ = delay_, env_ = 1, at_ = head_ = size_ = loudFor_ = 0, n_ = 0;
}

void Limiter::run(float *l, float *r, int n) {
    float most = 0;
    for (int i = 0; i < n; i++) most = std::max(most, std::max(std::fabs(l[i]), std::fabs(r[i])));
    if (most <= kCeiling && loudFor_ == 0 && env_ >= 1) {         // mostly, thanks to the headroom
        for (int i = 0; i < n; i++) {
            std::swap(l[i], lineL_[at_]);
            std::swap(r[i], lineR_[at_]);
            if (++at_ == delay_) at_ = 0;
        }
        return;
    }
    const int most_ = delay_ + 2;
    for (int i = 0; i < n; i++) {
        const float peak = std::max(std::fabs(l[i]), std::fabs(r[i]));
        const float need = peak > kCeiling ? kCeiling / peak : 1.f;
        loudFor_ = need < 1 ? 2 * delay_ + 1 : std::max(loudFor_ - 1, 0);
        while (size_ > 0 && least_[(head_ + size_ - 1) % most_] >= need) size_--;
        const int last = (head_ + size_) % most_;
        least_[last] = need, when_[last] = n_, size_++;
        while (when_[head_] < n_ - delay_) head_ = (head_ + 1) % most_, size_--;
        const float held = least_[head_];
        sum_ += held - box_[at_];
        box_[at_] = held;
        const float smooth = std::min(1.f, static_cast<float>(sum_ / delay_));
        env_ = smooth < env_ ? smooth : env_ + (smooth - env_) * release_;
        std::swap(l[i], lineL_[at_]);
        std::swap(r[i], lineR_[at_]);
        l[i] *= env_, r[i] *= env_;
        if (++at_ == delay_) at_ = 0;
        n_++;
    }
    if (loudFor_ == 0 && env_ > 0.999999f) {     // calm again: everything as new, except the sound on its way
        env_ = 1, size_ = head_ = 0, n_ = 0, sum_ = delay_;
        std::fill(box_.begin(), box_.end(), 1.f);
    }
}

// --- the chain -----------------------------------------------------------------------------
Effects::Effects(int sampleRate)
    : sampleRate_(sampleRate), smooth_(static_cast<float>(1 - std::exp(-1.0 / (kSmoothSeconds * sampleRate)))),
      turn_(2 * M_PI * kPanHz / sampleRate), reverb_(sampleRate), limiter_(sampleRate) {
    for (auto &f : under_) f.lowPass(sampleRate, kUnderHz);
    phoneLow_.highPass(sampleRate, kPhoneLowHz);
    phoneHigh_.lowPass(sampleRate, kPhoneHighHz);
}

void Effects::set(const Params &p, bool now) {
    const bool stretched = std::fabs(p.speed - 1) > 1e-4f || std::fabs(p.pitch) > 1e-4f;
    bassTo_ = p.bass * kMostBassDb;
    beforeTo_ = static_cast<float>(
        std::pow(10.0, -(bassTo_ + p.reverb * kReverbHeadroomDb + (stretched ? kStretchHeadroomDb : 0)) * kLiveRoom / 20));
    wetTo_ = p.reverb * 1.5f;
    underTo_ = p.underwater, phoneTo_ = p.telephone, panTo_ = p.eightD;
    if (now) {
        before_ = beforeTo_, wet_ = wetTo_, underMix_ = underTo_, phoneMix_ = phoneTo_, panMix_ = panTo_;
        bassDb_ = bassTo_;
        bass_.lowShelf(sampleRate_, kBassHz, bassDb_);
    }
}

void Effects::clear() {
    bass_.clear(), phoneLow_.clear(), phoneHigh_.clear();
    for (auto &f : under_) f.clear();
    reverb_.clear();
    limiter_.clear();
}

bool Effects::idle() const {
    return before_ == 1 && beforeTo_ == 1 && bassDb_ == 0 && bassTo_ == 0 && wet_ == 0 && wetTo_ == 0 &&
           underMix_ == 0 && underTo_ == 0 && phoneMix_ == 0 && phoneTo_ == 0 && panMix_ == 0 && panTo_ == 0;
}

void Effects::run(float *l, float *r, int n) {
    if (!idle()) {
        for (int i = 0; i < n; i += kBlock) block(l + i, r + i, std::min(kBlock, n - i));
    }
    limiter_.run(l, r, n);
}

void Effects::block(float *l, float *r, int n) {
    float a[kBlock], b[kBlock], mix[kBlock];

    if (before_ != beforeTo_) {
        Glide g{before_, beforeTo_, smooth_};
        for (int i = 0; i < n; i++) {
            const float v = g.next();
            l[i] *= v, r[i] *= v;
        }
        before_ = g.end();
    } else if (before_ != 1) {
        for (int i = 0; i < n; i++) l[i] *= before_, r[i] *= before_;
    }

    if (bassDb_ != bassTo_) {                    // in small steps, or moving the slider would crackle
        bassDb_ += (bassTo_ - bassDb_) * (1 - std::exp(-n / (kSmoothSeconds * sampleRate_)));
        if (std::fabs(bassTo_ - bassDb_) < 0.005) bassDb_ = bassTo_;
        bass_.lowShelf(sampleRate_, kBassHz, bassDb_);
        if (bassDb_ == 0) bass_.clear();
    }
    if (bassDb_ != 0) bass_.run(l, n, 0), bass_.run(r, n, 1);

    // How much of an effect is in the mix. False if none is, and then it doesn't run at all.
    const auto strength = [&](float &now, float goal) {
        if (now == 0 && goal == 0) return false;
        Glide g{now, goal, smooth_};
        if (now == goal) std::fill(mix, mix + n, goal);
        else for (int i = 0; i < n; i++) mix[i] = g.next();
        now = g.end();
        return true;
    };
    const auto blend = [&] {
        for (int i = 0; i < n; i++) l[i] += (a[i] - l[i]) * mix[i], r[i] += (b[i] - r[i]) * mix[i];
    };
    const auto copy = [&] { std::memcpy(a, l, sizeof(float) * n), std::memcpy(b, r, sizeof(float) * n); };

    if (strength(underMix_, underTo_)) {
        copy();
        for (auto &f : under_) f.run(a, n, 0), f.run(b, n, 1);
        blend();
        if (underMix_ == 0) for (auto &f : under_) f.clear();
    }
    if (strength(phoneMix_, phoneTo_)) {
        copy();
        phoneLow_.run(a, n, 0), phoneLow_.run(b, n, 1), phoneHigh_.run(a, n, 0), phoneHigh_.run(b, n, 1);
        for (int i = 0; i < n; i++) a[i] = std::tanh(a[i] * kPhoneDrive), b[i] = std::tanh(b[i] * kPhoneDrive);
        blend();
        if (phoneMix_ == 0) phoneLow_.clear(), phoneHigh_.clear();
    }
    if (strength(wet_, wetTo_)) {
        reverb_.run(l, r, a, b, n);
        for (int i = 0; i < n; i++) l[i] += a[i] * mix[i], r[i] += b[i] * mix[i];
        if (wet_ == 0) reverb_.clear();
    }
    if (strength(panMix_, panTo_)) {
        for (int i = 0; i < n; i++) {
            const float around = static_cast<float>(std::sin(phase_ + turn_ * (i + 1)));
            l[i] *= 1 + (std::sqrt(0.5f * (1 - around)) - 1) * mix[i];
            r[i] *= 1 + (std::sqrt(0.5f * (1 + around)) - 1) * mix[i];
        }
    }
    phase_ = std::fmod(phase_ + turn_ * n, 2 * M_PI);
}

}  // namespace sloreba
