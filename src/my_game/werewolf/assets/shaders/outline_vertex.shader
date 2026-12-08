#version 330 core

layout (location = 0) in vec2 vert;
layout (location = 1) in vec2 offset;
layout (location = 2) in vec2 scale;
layout (location = 3) in vec2 texcoord;
layout (location = 4) in float outline_amount;
out vec2 uvs;
out float outline_intensity;

void main() {
    uvs = texcoord;
    gl_Position = vec4(vec2(vert.x * scale.x, vert.y * scale.y) + vec2(offset.x, offset.y), 0.0, 1.0);
    outline_intensity = outline_amount;

}
