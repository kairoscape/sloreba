// Sloreba's sound engine for Android: the same sound as src/stream.py and src/dsp.py on the computer.
//
//   song -> speed and pitch -> headroom -> bass -> underwater -> telephone -> reverb -> 8D -> limiter
//
// Sound goes in as it is decoded and comes out as it gets ready. Whatever is switched off costs nothing:
// with every effect off, a song is only copied. All calls come from one thread, the one that plays.
#pragma once

#include <cstdint>
#include <memory>
#include <vector>

namespace sloreba {

struct Params {
    float speed = 1.f;        // 0.75 = "slowed"
    float pitch = 0.f;        // semitones, independent of speed
    bool keepPitch = true;    // false = vinyl style: slower also sounds deeper
    float reverb = 0.f;       // 0..1
    float bass = 0.f;         // 0..1
    bool underwater = false;
    bool telephone = false;
    bool eightD = false;
};

using Channel = std::vector<float>;

struct Stereo {
    Channel ch[2];

    int size() const { return static_cast<int>(ch[0].size()); }
    void clear() { ch[0].clear(); ch[1].clear(); }
    void append(const float *l, const float *r, int n) {
        ch[0].insert(ch[0].end(), l, l + n);
        ch[1].insert(ch[1].end(), r, r + n);
    }
    void dropFront(int n) {
        for (auto &c : ch) c.erase(c.begin(), c.begin() + n);
    }
    void silence(int n) {
        for (auto &c : ch) c.resize(c.size() + n, 0.f);
    }
};

// One way of changing speed and pitch. Which one depends on the settings; see kindOf().
class Stretch {
public:
    virtual ~Stretch() = default;
    virtual void set(const Params &p) = 0;
    // What came just before the first feed(), so that it starts in full swing.
    virtual void prime(const float *l, const float *r, int n) = 0;
    virtual int primeLength() const = 0;
    virtual void feed(const float *l, const float *r, int n, Stereo &out) = 0;
    virtual void finish(Stereo &out) = 0;        // everything that is still inside
};

class Effects;

class Engine {
public:
    explicit Engine(int sampleRate);
    ~Engine();

    void set(const Params &p);
    void feed(const int16_t *in, int frames, int channels);
    // The song ends here and nothing follows: let out what is inside, and the reverb for up to so long.
    void finish(float ringSeconds);
    // Forget everything: the next sound comes from somewhere else.
    void reset();

    int available() const { return static_cast<int>(out_.size() / 2 - outRead_); }
    int read(int16_t *out, int frames);

    // Frames of the song that went in but are not in what came out yet.
    double inside() const { return static_cast<double>(fed_) - position_; }
    // Frames of the song that one frame of sound covers.
    double speed() const { return params_.speed; }
    bool idle() const;                           // nothing to do but copy

private:
    enum class Kind { Plain, Tape, Rubber, TapeRubber };
    static Kind kindOf(const Params &p);
    std::unique_ptr<Stretch> make(Kind kind) const;
    void change(Kind kind);
    void blend(bool end);
    void remember(const float *l, const float *r, int n);
    void emit(Stereo &x);

    int sampleRate_;
    Params params_;
    Kind kind_ = Kind::Plain;
    std::unique_ptr<Stretch> stretch_;
    std::unique_ptr<Effects> effects_;
    std::unique_ptr<Stretch> old_;               // while going over from one Stretch to the next
    Stereo in_, made_, last_, fresh_;            // last_: what the old one made, fresh_: the new one
    int faded_ = 0;
    Stereo history_;                             // the last of the song, to start another Stretch from
    int plainFor_ = 0;                           // frames since the speed and pitch are the song's own again
    int drop_ = 0;                               // frames of the limiter's delay still to leave out
    int rise_ = 0;                               // frames into the short fade after a jump
    std::vector<int16_t> out_;
    size_t outRead_ = 0;
    int64_t fed_ = 0;
    double position_ = 0;
};

}  // namespace sloreba
