//
//  ildaEdgeBlend.h
//  ofxOceanodeLaser
//
//  Hides the seam of closed shapes. A laser switches on and off where a closed shape
//  starts, which shows as a bright spot or a gap. This node runs each closed Fatline
//  past its start point, over its first vertices again, fading the first pass in and
//  the second pass out so that both add up to the full colour.
//

#ifndef ildaEdgeBlend_h
#define ildaEdgeBlend_h

#include "ofxOceanodeNodeModel.h"
#include "ofxFatLine.h"

class ildaEdgeBlend : public ofxOceanodeNodeModel {
public:
    ildaEdgeBlend() : ofxOceanodeNodeModel("ILDA Edge Blend"){
        description = "Hides the seam of closed laser shapes. A laser switches on and off where a closed shape starts, "
            "which shows as a bright spot or a gap. This node runs each closed Fatline past its start point, over its "
            "first vertices again, fading the first pass in and the second pass out so that both add up to the full "
            "colour. Place it between the Fatline source and ILDA Shape.\n\n"
            "**Inputs**\n\n"
            "**[ v In]** Fatline vector to blend. Open Fatlines pass through unchanged.\n\n"
            "**[ Width]** Number of vertices after the start point that the blend spans. It is limited to one less "
            "than the vertex count of each shape. 0 turns the blend off.\n\n"
            "**[ Gamma]** Curve of the fade. At 1 the fade is linear and the two passes add up to exactly the full "
            "colour. Higher values make the overlap darker and lower values make it brighter, to even out the seam on "
            "the real laser.\n\n"
            "**Outputs**\n\n"
            "**[ v Out]** Blended Fatline vector. Each closed shape comes out as an open one that starts black, runs "
            "once around and continues over its first vertices until it is black again.\n\n"
            "**Notes**\n\n"
            "A shape counts as closed when its closed flag is set or when its last vertex lies on its first one. Width "
            "counts vertices, not distance, so the blend is longer where vertices are far apart. Red, green, blue and "
            "alpha fade together because Fatline colours are premultiplied.";
    }

    void setup() override {
        addParameter(vInput.set("v In", {ofxFatLine()}));
        addParameter(width.set("Width", 8, 0, 500));
        addParameter(gamma.set("Gamma", 1, 0.1, 5));
        addOutputParameter(vOutput.set("v Out", {ofxFatLine()}));

        listeners.push(vInput.newListener([this](vector<ofxFatLine> &lines){ blend(lines); }));
        listeners.push(width.newListener([this](int &){ blendCurrentInput(); }));
        listeners.push(gamma.newListener([this](float &){ blendCurrentInput(); }));
    }

    // Fatline listeners must not run while a preset loads (see ILDA Shape).
    void presetWillBeLoaded() override {
        disable = true;
    }

    void presetHasLoaded() override {
        disable = false;
    }

private:
    // Width and Gamma also apply to a shape that is not being sent again.
    void blendCurrentInput(){
        vector<ofxFatLine> lines = vInput.get();
        blend(lines);
    }

    void blend(vector<ofxFatLine> &lines){
        if(disable) return;
        vector<ofxFatLine> blended;
        blended.reserve(lines.size());
        for(auto &line : lines){
            const auto &vertices = line.getVertices();
            const vector<ofFloatColor> colors = line.getColors();

            // A loop is a closed Fatline, or an open one that ends on its start point
            // (the test ILDA Shape uses). The repeated end point is then left out.
            int loopSize = vertices.size();
            bool loop = line.isClosed();
            if(!loop && loopSize > 3 && glm::distance(vertices.front(), vertices.back()) < 0.001f){
                loop = true;
                loopSize--;
            }
            // The blend stays shorter than the loop, so the output never ends on its
            // start point: ILDA Shape would close it again and draw the seam back.
            const int blendSize = std::min(width.get(), loopSize - 1);
            if(!loop || blendSize < 1 || colors.size() != vertices.size()){
                blended.push_back(line);
                continue;
            }

            // Once around the loop, back to the start point, then over the blend again.
            const int outSize = loopSize + blendSize + 1;
            vector<glm::vec3> outVertices(outSize);
            vector<ofFloatColor> outColors(outSize);
            vector<double> outWeights(outSize);
            for(int i = 0; i < outSize; i++){
                const int source = i % loopSize;
                // The first pass fades in over the blend and the second pass fades out
                // over the same vertices.
                float level = 1.0f;
                if(i < blendSize){
                    level = std::pow((float)i / blendSize, gamma.get());
                }
                else if(i > loopSize){
                    level = std::pow(1.0f - (float)(i - loopSize) / blendSize, gamma.get());
                }
                outVertices[i] = vertices[source];
                // Colours arrive premultiplied, so alpha fades with them.
                const ofFloatColor &color = colors[source];
                outColors[i].set(color.r * level, color.g * level, color.b * level, color.a * level);
                outWeights[i] = line.getWeight(source);
            }
            ofxFatLine blendedLine;
            blendedLine.add(outVertices, outColors, outWeights);
            blended.push_back(blendedLine);
        }
        vOutput = blended;
    }

    ofParameter<vector<ofxFatLine>> vInput;
    ofParameter<int> width;
    ofParameter<float> gamma;
    ofParameter<vector<ofxFatLine>> vOutput;

    ofEventListeners listeners;

    bool disable = false;
};

#endif /* ildaEdgeBlend_h */
