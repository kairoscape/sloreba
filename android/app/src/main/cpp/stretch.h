// Speed and pitch, as in src/stream.py: Rubber Band keeps the key, tape style only reads faster or slower.
#pragma once

#include <memory>

#include "engine.h"

namespace sloreba {

std::unique_ptr<Stretch> makePlain();
std::unique_ptr<Stretch> makeTape();
std::unique_ptr<Stretch> makeRubber(int sampleRate, bool tape);

}  // namespace sloreba
