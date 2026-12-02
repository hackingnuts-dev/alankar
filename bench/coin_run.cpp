// Coin Run in C++, with raylib directly: the same game as examples/coin_run/coin_run.alk, for the games speed
// test (alankar bench --games). It does the same work each frame, the same way: the same sprites, the same physics,
// the same drawing (and the same text, in Segoe UI), the same music and sounds.
//
// It reads the same settings as an Alankar game, so the two are run and timed the same way:
//   ALANKAR_GAME_FRAMES=n  ALANKAR_GAME_STEP=s  ALANKAR_GAME_UNCAPPED=1  ALANKAR_GAME_HIDDEN=1
//   ALANKAR_GAME_STATS=1  ALANKAR_GAME_SCREENSHOT=f  ALANKAR_GAME_INPUT="frame:key K down; ..." (keys only)
// and times frames as games_bridge.c does: "work" from the frame's start until it is handed to the graphics card,
// and the whole frame from the end of one to the end of the next.

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <algorithm>
#include <string>
#include <vector>

#include "raylib.h"
#include "rlgl.h"

extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 0x00000001;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

static double setting(const char *name) {
    const char *written = getenv(name);
    return written ? atof(written) : 0;
}

struct Sprite {
    double x = 0, y = 0, width = 0, height = 0, x_speed = 0, y_speed = 0;
    Texture2D *texture = nullptr;  // (none: a coloured box)
    Color colour = WHITE;
    int pictures = 1, frame = 1;
    double clock = 0;
    bool hidden = false, standing = false, flipped = false;
};

// --- the frame, its timing, and the keys ---------------------------------------------------------------------

static long long frames, frame_limit;
static double step_seconds, frame_seconds = 1.0 / 60, last_time, frame_started, previous_end;
static bool want_stats;
static const char *screenshot;
static std::vector<double> frame_times, work_times;

static bool key_now[400], key_before[400], script_keys[400];
static const char *script;

static void play_script(long long frame) {
    for (const char *at = script; at && *at;) {
        size_t length = strcspn(at, ";");  // (each event, up to its ';', as games_bridge.c reads them)
        char event[128];
        snprintf(event, sizeof event, "%.*s", (int)(length < sizeof event ? length : sizeof event - 1), at);
        long long when;
        int key;
        char state[8] = "";
        if (sscanf(event, " %lld : key %d %7s", &when, &key, state) == 3 && when == frame && key >= 0 && key < 400)
            script_keys[key] = strcmp(state, "down") == 0;
        at += length;
        if (*at == ';') at++;
    }
}

static void read_keys() {
    memcpy(key_before, key_now, sizeof key_now);
    if (script) {
        play_script(frames + 1);
        memcpy(key_now, script_keys, sizeof key_now);
        return;
    }
    for (int k = 32; k < 400; k++) key_now[k] = IsKeyDown(k);
}

static bool down(int key) { return key_now[key]; }
static bool pressed(int key) { return key_now[key] && !key_before[key]; }

static double stick_x() {
    if (script || !IsGamepadAvailable(0)) return 0;
    double v = GetGamepadAxisMovement(0, 0);
    return fabs(v) < 0.1 ? 0 : v;
}

static bool button_pressed() {  // (the controller's A button, read as games_bridge.c reads it)
    static bool before;
    bool now = !script && IsGamepadAvailable(0) && IsGamepadButtonDown(0, GAMEPAD_BUTTON_RIGHT_FACE_DOWN);
    bool was = before;
    before = now;
    return now && !was;
}

static void end_frame() {
    double work = GetTime() - frame_started;
    if (screenshot && frame_limit && frames == frame_limit) {
        rlDrawRenderBatchActive();
        Image shot = LoadImageFromScreen();
        ExportImage(shot, screenshot);
        UnloadImage(shot);
    }
    EndDrawing();
    double now = GetTime();
    if (want_stats) {
        frame_times.push_back(now - previous_end);
        work_times.push_back(work);
    }
    previous_end = now;
}

static void summarise(const char *name, std::vector<double> times) {
    double total = 0;
    for (double t : times) total += t;
    std::sort(times.begin(), times.end());
    size_t count = times.size();
    fprintf(stderr, "\"%s_mean_ms\": %.4f, \"%s_p50_ms\": %.4f, \"%s_p99_ms\": %.4f, \"%s_max_ms\": %.4f", name,
            1000 * total / count, name, 1000 * times[count / 2], name, 1000 * times[(count * 99) / 100], name,
            1000 * times[count - 1]);
}

static void write_stats() {
    if (!want_stats || frame_times.size() < 2) return;
    std::vector<double> whole(frame_times.begin() + 1, frame_times.end());  // (the first includes starting up)
    std::vector<double> work(work_times.begin() + 1, work_times.end());
    double total = 0;
    for (double t : whole) total += t;
    fprintf(stderr, "ALANKAR_GAME_STATS {\"frames\": %zu, \"fps\": %.2f, ", whole.size(), whole.size() / total);
    summarise("frame", whole);
    fprintf(stderr, ", ");
    summarise("work", work);
    fprintf(stderr, "}\n");
}

// --- sprites and physics --------------------------------------------------------------------------------------

static Texture2D load_picture(const char *name) {
    Texture2D texture = LoadTexture(name);
    if (texture.id == 0) {
        fprintf(stderr, "I can't read the picture %s.\n", name);
        exit(1);
    }
    SetTextureFilter(texture, TEXTURE_FILTER_BILINEAR);
    return texture;
}

static Sprite picture_sprite(Texture2D *texture, int pictures, double x, double y) {
    Sprite s;
    s.texture = texture;
    s.pictures = pictures;
    s.width = (double)texture->width / pictures;
    s.height = texture->height;
    s.x = x;
    s.y = y;
    return s;
}

static Sprite box(double width, double height, Color colour, double x, double y) {
    Sprite s;
    s.width = width;
    s.height = height;
    s.colour = colour;
    s.x = x;
    s.y = y;
    return s;
}

static bool overlap(const Sprite &a, const Sprite &b) {
    if (a.hidden || b.hidden || &a == &b) return false;
    return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

static void move(Sprite &s) {
    s.x += s.x_speed * frame_seconds;
    s.y += s.y_speed * frame_seconds;
    s.standing = false;
}

static void keep_out(Sprite &a, const Sprite &b) {
    if (!overlap(a, b)) return;
    double out[4] = { a.x + a.width - b.x, b.x + b.width - a.x, a.y + a.height - b.y, b.y + b.height - a.y };
    int best = 0;
    for (int i = 1; i < 4; i++)
        if (out[i] < out[best]) best = i;
    switch (best) {
    case 0: a.x -= out[0]; if (a.x_speed > 0) a.x_speed = 0; break;
    case 1: a.x += out[1]; if (a.x_speed < 0) a.x_speed = 0; break;
    case 2: a.y -= out[2]; if (a.y_speed > 0) a.y_speed = 0; a.standing = true; break;
    case 3: a.y += out[3]; if (a.y_speed < 0) a.y_speed = 0; break;
    }
}

static void keep_on_screen(Sprite &s) {
    double width = GetScreenWidth(), height = GetScreenHeight();
    if (s.hidden) return;
    if (s.x < 0) { s.x = 0; if (s.x_speed < 0) s.x_speed = 0; }
    if (s.x + s.width > width) { s.x = width - s.width; if (s.x_speed > 0) s.x_speed = 0; }
    if (s.y < 0) { s.y = 0; if (s.y_speed < 0) s.y_speed = 0; }
    if (s.y + s.height >= height) { s.y = height - s.height; if (s.y_speed > 0) s.y_speed = 0; s.standing = true; }
}

static void animate(Sprite &s, double rate) {
    if (s.pictures <= 1) return;
    s.clock += frame_seconds;
    while (s.clock >= 1 / rate) {
        s.clock -= 1 / rate;
        s.frame = s.frame >= s.pictures ? 1 : s.frame + 1;
    }
}

static void draw(const Sprite &s) {
    if (s.hidden) return;
    if (!s.texture) {
        DrawRectangleRec({ (float)s.x, (float)s.y, (float)s.width, (float)s.height }, s.colour);
        return;
    }
    float across = (float)s.texture->width / (float)s.pictures;
    Rectangle part = { across * (float)(s.frame - 1), 0, s.flipped ? -across : across, (float)s.texture->height };
    DrawTexturePro(*s.texture, part, { (float)s.x, (float)s.y, (float)s.width, (float)s.height }, { 0, 0 }, 0, WHITE);
}

// --- the game ------------------------------------------------------------------------------------------------------

static Font font;
static bool font_is_ttf;

static void text(const std::string &said, Color colour, double x, double y, double size) {
    DrawTextEx(font, said.c_str(), { (float)x, (float)y }, (float)size, font_is_ttf ? 0 : (float)size / 10, colour);
}

static std::string whole_number(double n) {
    char made[32];
    snprintf(made, sizeof made, "%.0f", n);
    return made;
}

int main() {
    unsigned int flags = FLAG_MSAA_4X_HINT;
    if (setting("ALANKAR_GAME_HIDDEN")) flags |= FLAG_WINDOW_HIDDEN;
    SetTraceLogLevel(LOG_WARNING);
    SetConfigFlags(flags);
    InitWindow(960, 540, "Coin Run");
    SetExitKey(KEY_NULL);
    frame_limit = (long long)setting("ALANKAR_GAME_FRAMES");
    step_seconds = setting("ALANKAR_GAME_STEP");
    bool uncapped = step_seconds > 0 || setting("ALANKAR_GAME_UNCAPPED") != 0;
    want_stats = setting("ALANKAR_GAME_STATS") != 0;
    screenshot = getenv("ALANKAR_GAME_SCREENSHOT");
    script = getenv("ALANKAR_GAME_INPUT");
    SetTargetFPS(uncapped ? 0 : 60);
    last_time = previous_end = GetTime();

    font = GetFontDefault();
    const char *windows = getenv("WINDIR");
    std::string segoe = std::string(windows ? windows : "C:\\Windows") + "\\Fonts\\segoeui.ttf";
    if (FileExists(segoe.c_str())) {
        Font loaded = LoadFontEx(segoe.c_str(), 96, nullptr, 0);
        if (loaded.texture.id != 0 && loaded.glyphCount > 0) {
            GenTextureMipmaps(&loaded.texture);
            SetTextureFilter(loaded.texture, TEXTURE_FILTER_TRILINEAR);
            font = loaded;
            font_is_ttf = true;
        }
    }

    Texture2D hero = load_picture("hero.png"), coin = load_picture("coin.png"), cloud = load_picture("cloud.png");
    Sprite player = picture_sprite(&hero, 4, 60, 400);
    const double speed = 280;

    Color dark_green = { 0, 117, 44, 255 }, brown = { 127, 106, 79, 255 }, sky_blue = { 102, 191, 255, 255 },
          gold = { 255, 203, 0, 255 };
    std::vector<Sprite> platforms = {
        box(960, 40, dark_green, 0, 500), box(180, 20, brown, 200, 400), box(160, 20, brown, 440, 320),
        box(180, 20, brown, 680, 240),    box(140, 20, brown, 420, 160), box(120, 20, brown, 120, 220),
        box(100, 20, brown, 820, 400),
    };
    std::vector<Sprite> coins;
    const double across[] = { 250, 300, 490, 540, 730, 780, 450, 500, 150, 860 };
    const double heights[] = { 370, 370, 290, 290, 210, 210, 130, 130, 190, 370 };
    for (int i = 0; i < 10; i++) coins.push_back(picture_sprite(&coin, 6, across[i], heights[i]));
    for (double x : { 620.0, 700.0, 380.0 }) coins.push_back(picture_sprite(&coin, 6, x, 470));
    std::vector<Sprite> clouds = { picture_sprite(&cloud, 1, 80, 50), picture_sprite(&cloud, 1, 560, 90) };
    for (Sprite &c : clouds) c.x_speed = 12;

    int score = 0;
    InitAudioDevice();
    bool audio = IsAudioDeviceReady();
    Music music = {};
    Sound jump_sound = {}, coin_sound = {};
    if (audio) {
        music = LoadMusicStream("music.wav");
        music.looping = true;
        PlayMusicStream(music);
        SetMasterVolume(0.7f);
        jump_sound = LoadSound("jump.wav");
        coin_sound = LoadSound("coin.wav");
    }
    auto jump = [&](Sprite &s) {
        if (s.standing) {
            s.y_speed = -640;
            if (audio) PlaySound(jump_sound);
        }
    };

    bool in_frame = false;
    while (true) {
        if (in_frame) end_frame();
        if (WindowShouldClose() || (frame_limit && frames >= frame_limit)) break;
        read_keys();
        if (audio) UpdateMusicStream(music);
        if (pressed(KEY_ESCAPE)) break;
        double now = GetTime();
        if (step_seconds > 0) frame_seconds = step_seconds;
        else if (frames > 0) frame_seconds = now - last_time;
        if (frame_seconds > 0.1) frame_seconds = 0.1;
        last_time = now;
        frames++;
        frame_started = now;
        BeginDrawing();
        ClearBackground(BLACK);
        in_frame = true;

        if (pressed(KEY_SPACE)) jump(player);
        if (pressed(KEY_UP)) jump(player);
        if (pressed(KEY_W)) jump(player);
        if (button_pressed()) jump(player);

        player.x_speed = speed * stick_x();
        if (down(KEY_LEFT) || down(KEY_A)) player.x_speed = -speed;
        if (down(KEY_RIGHT) || down(KEY_D)) player.x_speed = speed;
        if (player.x_speed < 0) player.flipped = true;
        if (player.x_speed > 0) player.flipped = false;

        player.y_speed += 1500 * frame_seconds;
        move(player);
        for (const Sprite &p : platforms) keep_out(player, p);
        keep_on_screen(player);

        if (player.x_speed != 0 && player.standing) animate(player, 12);
        else player.frame = 1;

        for (Sprite &c : coins)
            if (overlap(player, c)) {
                c.hidden = true;
                score++;
                if (audio) PlaySound(coin_sound);
            }
        for (Sprite &c : coins) animate(c, 10);

        for (Sprite &c : clouds) move(c);
        for (Sprite &c : clouds)
            if (c.x > GetScreenWidth()) c.x = -100;

        ClearBackground(sky_blue);
        for (const Sprite &c : clouds) draw(c);
        for (const Sprite &p : platforms) draw(p);
        for (const Sprite &c : coins) draw(c);
        draw(player);
        text("Coins: " + whole_number(score) + " of " + whole_number((double)coins.size()), WHITE, 20, 14, 32);
        long long fps = step_seconds > 0 ? llround(1 / step_seconds) : GetFPS();
        text(whole_number((double)fps) + " fps", WHITE, 860, 14, 20);
        if (score == (int)coins.size()) text("You got every coin!", gold, 300, 200, 48);
    }
    if (in_frame) end_frame();
    write_stats();
    if (audio) CloseAudioDevice();
    CloseWindow();
    return 0;
}
