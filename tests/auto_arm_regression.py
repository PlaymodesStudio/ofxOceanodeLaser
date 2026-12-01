#!/usr/bin/env python3
"""Exercise the production ILDA controller Auto Arm preset state, without a DAC."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OF_ROOT = Path(os.environ.get("OCEANODE_TEST_OF_ROOT", ROOT.parent.parent))


def method(source, signature):
    start = source.index(signature)
    opening = source.index("{", start)
    depth, end = 1, opening + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


def main():
    controller = (ROOT / "src/ildaController.h").read_text()
    assert 'ImGui::Checkbox("Auto Arm", &autoArm)' in controller
    assert "if(autoArm) armAllLasers();\n        else autoArmedDacs.clear();" in method(controller, "void update()")
    assert "getPresetLoadType() != ofxOceanodePresetLoadType_FullPreset) return;" in controller
    methods = "\n".join(method(controller, s) for s in (
        "void armAllLasers()", "static string presetStateFile(", "void savePresetState(", "void loadPresetState("))
    code = r'''
#include <nlohmann/json.hpp>
#include <cassert>
#include <filesystem>
#include <fstream>
#include <map>
#include <memory>
#include <string>
#include <vector>
using namespace std;
using ofJson = nlohmann::json;
static void ofSavePrettyJson(const string& path, const ofJson& json){ ofstream(path) << json.dump(4); }
static ofJson ofLoadJson(const string& path){ ifstream in(path); return ofJson::parse(in, nullptr, false); }
struct ofFile { static bool doesFileExist(const string& path){ return filesystem::exists(path); } };
struct Param { bool v=false; bool get() const { return v; } void setWithoutEventNotifications(bool b){ v=b; } };
struct Dac { bool armed=false; int calls=0; void setArmed(bool b){ armed=b; calls++; } };
struct Laser {
    Param armed; shared_ptr<Dac> dac;
    bool hasDac() const { return dac != nullptr; }
    shared_ptr<Dac> getDac(){ return dac; }
};
namespace ofxLaser { using Laser = ::Laser; using DacBase = ::Dac; }
struct Manager { vector<shared_ptr<Laser>> lasers; vector<shared_ptr<Laser>>& getLasers(){ return lasers; } };
struct Controller {
    Manager laser; bool autoArm=false; uint64_t lasersRevision=0;
    map<ofxLaser::Laser*, ofxLaser::DacBase*> autoArmedDacs;
''' + methods + r'''
};
int main(int, char** argv){
    const string dir = argv[1];
    Controller c;
    c.laser.lasers = {make_shared<Laser>(), make_shared<Laser>()};
    c.laser.lasers[0]->dac = make_shared<Dac>();

    // Old presets and New Preset recall Auto Arm off and leave lasers alone.
    c.autoArm = true; c.laser.lasers[1]->armed.v = true;
    c.loadPresetState(dir);
    assert(!c.autoArm && c.laser.lasers[1]->armed.get() && !c.laser.lasers[0]->armed.get());
    c.autoArm = true; c.loadPresetState("");
    assert(!c.autoArm);
    c.savePresetState("");

    // Round trip: saved on, recalled on, and every laser gets armed.
    c.laser.lasers[1]->armed.v = false;
    c.autoArm = true; c.savePresetState(dir);
    c.autoArm = false; c.loadPresetState(dir);
    assert(c.autoArm && c.lasersRevision == 1);
    assert(c.laser.lasers[0]->armed.get() && c.laser.lasers[0]->dac->armed);
    assert(c.laser.lasers[1]->armed.get());
    c.armAllLasers();
    assert(c.lasersRevision == 1); // nothing changed, nodes are not resynced
    assert(c.laser.lasers[0]->dac->calls == 1); // re-arming restarts DAC blanking

    // `armed` restored true at startup without the DAC being told.
    c.autoArmedDacs.clear();
    c.laser.lasers[0]->dac->armed = false;
    c.armAllLasers();
    assert(c.laser.lasers[0]->dac->armed && c.lasersRevision == 1);

    // A DAC assignment resets `armed`; the per-update call arms it again.
    c.laser.lasers[1]->dac = make_shared<Dac>(); c.laser.lasers[1]->armed.v = false;
    c.armAllLasers();
    assert(c.laser.lasers[1]->dac->armed && c.lasersRevision == 2);

    // Saved off, and a malformed file, both recall off.
    c.autoArm = false; c.savePresetState(dir); c.autoArm = true; c.loadPresetState(dir);
    assert(!c.autoArm);
    ofstream(dir + "/ildaController.json") << "{\"autoArm\": 3}";
    c.autoArm = true; c.loadPresetState(dir);
    assert(!c.autoArm);
    return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix="auto-arm-") as tmp:
        source, binary = Path(tmp) / "test.cpp", Path(tmp) / "test"
        source.write_text(code)
        subprocess.run([os.environ.get("CXX", "clang++"), "-std=c++17", "-g",
                        "-I", str(OF_ROOT / "libs/json/include"),
                        str(source), "-o", str(binary)], check=True)
        preset = Path(tmp) / "preset"
        preset.mkdir()
        subprocess.run([str(binary), str(preset)], check=True, timeout=10)
    print("Auto Arm regression passed: preset round trip, missing/empty/malformed state, arming with and without DAC, re-arm after DAC assignment, DAC out of sync with its flag, no repeated arming.")


if __name__ == "__main__":
    main()
