#!/usr/bin/env python3
"""Exercise the ILDA controller's per-laser Warping zone selection, without ofxLaser."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def body(source, signature):
    opening = source.index("{", source.index(signature))
    depth, end = 1, opening + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[opening:end]


def main():
    controller = (ROOT / "src/ildaController.h").read_text()
    # The combo must write the laser's own entry, and the list must be persisted.
    assert "selectedZoneIds[i] = zones[zoneIndex].stableId;" in controller
    assert "int selectedZoneIndex = getSelectedZoneIndex(i);" in controller
    assert 'json["selectedZones"].push_back(' in body(controller, "void saveZones()")
    assert 'json.contains("selectedZones")' in body(controller, "void loadZones()")
    assert "selectedZoneIds.erase(" in body(controller, "void deleteManagedLaser(int laserIndex)")
    code = r'''
#include <cassert>
#include <string>
#include <vector>
using namespace std;
struct ZoneConfig { string stableId; vector<bool> assigned; };
struct Manager { int n = 2; int getNumLasers() const { return n; } };
struct Controller {
    Manager laser;
    vector<ZoneConfig> zones;
    vector<string> selectedZoneIds;
    int getSelectedZoneIndex(int laserIndex)''' + body(controller, "int getSelectedZoneIndex(int laserIndex)") + r'''
};
int main(){
    Controller c;
    c.zones = {{"a", {true, false}}, {"b", {false, true}}, {"c", {false, false}}};

    // No stored selection (older ildaZones.json): first assigned zone per laser.
    assert(c.getSelectedZoneIndex(0) == 0 && c.getSelectedZoneIndex(1) == 1);
    assert(c.selectedZoneIds == vector<string>({"a", "b"}));

    // Selections are independent between lasers.
    c.selectedZoneIds[0] = "c";
    assert(c.getSelectedZoneIndex(0) == 2 && c.getSelectedZoneIndex(1) == 1);

    // Stable IDs survive zone reordering.
    swap(c.zones[0], c.zones[2]);
    assert(c.getSelectedZoneIndex(0) == 0 && c.getSelectedZoneIndex(1) == 1);

    // A deleted zone falls back and the stale ID is rewritten.
    c.zones.erase(c.zones.begin());
    assert(c.getSelectedZoneIndex(0) == 1 && c.selectedZoneIds[0] == "a");
    assert(c.getSelectedZoneIndex(1) == 0 && c.selectedZoneIds[1] == "b");

    // A laser with nothing assigned starts on the first zone.
    c.laser.n = 3;
    assert(c.getSelectedZoneIndex(2) == 0 && c.selectedZoneIds.size() == 3);

    // More saved entries than lasers are harmless.
    c.laser.n = 1;
    assert(c.getSelectedZoneIndex(0) == 1);
    return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix="zone-selection-") as tmp:
        source, binary = Path(tmp) / "test.cpp", Path(tmp) / "test"
        source.write_text(code)
        subprocess.run([os.environ.get("CXX", "clang++"), "-std=c++17", "-g",
                        str(source), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True, timeout=10)
    print("Zone selection regression passed: per-laser independence, assigned-zone fallback, reorder, deleted zone, extra lasers and entries.")


if __name__ == "__main__":
    main()
