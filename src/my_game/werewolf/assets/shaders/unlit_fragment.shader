#version 330 core
//composites the lit scene with emissive/unlit overlays
uniform sampler2D tex;
uniform sampler2D lit_layer;
uniform sampler2D albedo;
uniform bool lighting;

in vec2 uvs;
layout (location = 0) out vec4 f_color;

void main() {
    vec4 texel = texture(tex, uvs).rgba;
    vec4 base = texture(albedo, uvs).rgba;
    if (lighting)
        base = texture(lit_layer, vec2(uvs.r, 1.0 - uvs.g)).rgba;

    vec4 mixed = vec4(
        mix(base.r, texel.r, texel.a),
        mix(base.g, texel.g, texel.a),
        mix(base.b, texel.b, texel.a),
        texel.a
    );
    if(texel.a == 0.0)
        f_color = base;
    else
        f_color = mixed;
}
