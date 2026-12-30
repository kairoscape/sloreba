// The door between the app (sound/Engine.kt) and the sound engine.
#include <jni.h>

#include "engine.h"

using sloreba::Engine;

static Engine *at(jlong handle) { return reinterpret_cast<Engine *>(handle); }

static int16_t *samples(JNIEnv *env, jobject buffer, jint offset) {
    return reinterpret_cast<int16_t *>(static_cast<char *>(env->GetDirectBufferAddress(buffer)) + offset);
}

#define CALL(type, name) extern "C" JNIEXPORT type JNICALL Java_com_kairoscape_sloreba_sound_Engine_##name

// 0: there is no memory for it. The app then plays songs as they are.
CALL(jlong, create)(JNIEnv *, jclass, jint sampleRate) {
    try {
        return reinterpret_cast<jlong>(new Engine(sampleRate));
    } catch (...) {
        return 0;
    }
}

CALL(void, destroy)(JNIEnv *, jclass, jlong handle) { delete at(handle); }

CALL(void, set)(JNIEnv *, jclass, jlong handle, jfloat speed, jfloat pitch, jboolean keepPitch, jfloat reverb,
                jfloat bass, jboolean underwater, jboolean telephone, jboolean eightD) {
    sloreba::Params p;
    p.speed = speed, p.pitch = pitch, p.keepPitch = keepPitch, p.reverb = reverb, p.bass = bass;
    p.underwater = underwater, p.telephone = telephone, p.eightD = eightD;
    at(handle)->set(p);
}

// Returns how many frames of sound are ready.
CALL(jint, feed)(JNIEnv *env, jclass, jlong handle, jobject buffer, jint offset, jint frames, jint channels) {
    at(handle)->feed(samples(env, buffer, offset), frames, channels);
    return at(handle)->available();
}

CALL(jint, finish)(JNIEnv *, jclass, jlong handle, jfloat ringSeconds) {
    at(handle)->finish(ringSeconds);
    return at(handle)->available();
}

CALL(void, read)(JNIEnv *env, jclass, jlong handle, jobject buffer, jint frames) {
    at(handle)->read(samples(env, buffer, 0), frames);
}

CALL(void, reset)(JNIEnv *, jclass, jlong handle) { at(handle)->reset(); }

CALL(jdouble, inside)(JNIEnv *, jclass, jlong handle) { return at(handle)->inside(); }
