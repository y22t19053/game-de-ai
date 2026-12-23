// game-de-ai v1.0.0 - Portable Native C++17 PreToolUse/PostToolUse Safety & Circuit-Breaker Hook
// Configurable via env vars: AGENT_READONLY_DIRS (semicolon-separated) and AGENT_MAX_STEPS (default 180)
// Strictly conforms to hooks.md protojson contract; fails open on malformed input.
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

namespace fs = std::filesystem;

namespace {

std::string to_lower(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

std::string trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && std::isspace(static_cast<unsigned char>(s[a]))) ++a;
    while (b > a && std::isspace(static_cast<unsigned char>(s[b - 1]))) --b;
    return s.substr(a, b - a);
}

std::string json_escape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 16);
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out += static_cast<char>(c);
                }
        }
    }
    return out;
}

// Minimal recursive-descent JSON value to reliably extract nested toolCall/args fields.
struct JVal {
    enum Type { J_NULL, J_BOOL, J_NUM, J_STR, J_ARR, J_OBJ } type = J_NULL;
    bool b = false;
    long long num = 0;
    std::string str;
    std::vector<JVal> arr;
    std::unordered_map<std::string, JVal> obj;

    const JVal* get(const std::string& k) const {
        if (type != J_OBJ) return nullptr;
        auto it = obj.find(k);
        return it == obj.end() ? nullptr : &it->second;
    }
    std::string as_str() const { return type == J_STR ? str : ""; }
};

class JParser {
    const std::string& s_;
    size_t i_ = 0;
    void skip_ws() {
        while (i_ < s_.size() && std::isspace(static_cast<unsigned char>(s_[i_]))) ++i_;
    }
    static void append_utf8(std::string& out, uint32_t cp) {
        if (cp <= 0x7F) {
            out += static_cast<char>(cp);
        } else if (cp <= 0x7FF) {
            out += static_cast<char>(0xC0 | (cp >> 6));
            out += static_cast<char>(0x80 | (cp & 0x3F));
        } else if (cp <= 0xFFFF) {
            out += static_cast<char>(0xE0 | (cp >> 12));
            out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (cp & 0x3F));
        } else {
            out += static_cast<char>(0xF0 | (cp >> 18));
            out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
            out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (cp & 0x3F));
        }
    }
    bool parse_hex4(uint32_t& out) {
        if (i_ + 4 > s_.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[i_++];
            out <<= 4;
            if (c >= '0' && c <= '9') out |= (c - '0');
            else if (c >= 'a' && c <= 'f') out |= (c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') out |= (c - 'A' + 10);
            else return false;
        }
        return true;
    }
    bool parse_str(std::string& out) {
        if (i_ >= s_.size() || s_[i_] != '"') return false;
        ++i_;
        out.clear();
        while (i_ < s_.size()) {
            char c = s_[i_++];
            if (c == '"') return true;
            if (c == '\\') {
                if (i_ >= s_.size()) return false;
                char e = s_[i_++];
                switch (e) {
                    case '"': out += '"'; break;
                    case '\\': out += '\\'; break;
                    case '/': out += '/'; break;
                    case 'b': out += '\b'; break;
                    case 'f': out += '\f'; break;
                    case 'n': out += '\n'; break;
                    case 'r': out += '\r'; break;
                    case 't': out += '\t'; break;
                    case 'u': {
                        uint32_t cp = 0;
                        if (!parse_hex4(cp)) return false;
                        if (cp >= 0xD800 && cp <= 0xDBFF && i_ + 2 <= s_.size() && s_[i_] == '\\' && s_[i_ + 1] == 'u') {
                            i_ += 2;
                            uint32_t lo = 0;
                            if (parse_hex4(lo) && lo >= 0xDC00 && lo <= 0xDFFF) {
                                cp = 0x10000 + (((cp - 0xD800) << 10) | (lo - 0xDC00));
                            }
                        }
                        append_utf8(out, cp);
                        break;
                    }
                    default: out += e; break;
                }
            } else {
                out += c;
            }
        }
        return false;
    }

   public:
    explicit JParser(const std::string& s) : s_(s) {}
    bool parse(JVal& v) {
        skip_ws();
        if (i_ >= s_.size()) return false;
        char c = s_[i_];
        if (c == '"') {
            v.type = JVal::J_STR;
            return parse_str(v.str);
        }
        if (c == '{') {
            v.type = JVal::J_OBJ;
            ++i_;
            skip_ws();
            if (i_ < s_.size() && s_[i_] == '}') { ++i_; return true; }
            while (i_ < s_.size()) {
                skip_ws();
                std::string k;
                if (!parse_str(k)) return false;
                skip_ws();
                if (i_ >= s_.size() || s_[i_] != ':') return false;
                ++i_;
                JVal child;
                if (!parse(child)) return false;
                v.obj.emplace(std::move(k), std::move(child));
                skip_ws();
                if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
                if (i_ < s_.size() && s_[i_] == '}') { ++i_; return true; }
                return false;
            }
            return false;
        }
        if (c == '[') {
            v.type = JVal::J_ARR;
            ++i_;
            skip_ws();
            if (i_ < s_.size() && s_[i_] == ']') { ++i_; return true; }
            while (i_ < s_.size()) {
                JVal child;
                if (!parse(child)) return false;
                v.arr.push_back(std::move(child));
                skip_ws();
                if (i_ < s_.size() && s_[i_] == ',') { ++i_; continue; }
                if (i_ < s_.size() && s_[i_] == ']') { ++i_; return true; }
                return false;
            }
            return false;
        }
        if (s_.compare(i_, 4, "true") == 0) { v.type = JVal::J_BOOL; v.b = true; i_ += 4; return true; }
        if (s_.compare(i_, 5, "false") == 0) { v.type = JVal::J_BOOL; v.b = false; i_ += 5; return true; }
        if (s_.compare(i_, 4, "null") == 0) { v.type = JVal::J_NULL; i_ += 4; return true; }
        if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) {
            size_t st = i_;
            if (s_[i_] == '-') ++i_;
            while (i_ < s_.size() && (std::isdigit(static_cast<unsigned char>(s_[i_])) || s_[i_] == '.' ||
                                       s_[i_] == 'e' || s_[i_] == 'E' || s_[i_] == '+' || s_[i_] == '-')) {
                ++i_;
            }
            v.type = JVal::J_NUM;
            v.num = std::strtoll(s_.substr(st, i_ - st).c_str(), nullptr, 10);
            return true;
        }
        return false;
    }
};

uint64_t fnv1a64(const std::string& s) {
    uint64_t h = 14695981039346656037ULL;
    for (unsigned char c : s) {
        h ^= c;
        h *= 1099511628211ULL;
    }
    return h;
}

struct HookState {
    long long start_step = -1;
    uint64_t fail_hash = 0;
    int fail_streak = 0;
};

fs::path state_file_path(const std::string& conv_id) {
    const char* tmp = std::getenv("TEMP");
    if (!tmp || !*tmp) tmp = std::getenv("TMP");
    fs::path dir = tmp ? fs::path(tmp) : fs::temp_directory_path();
    std::string safe;
    for (char c : conv_id) {
        if (std::isalnum(static_cast<unsigned char>(c)) || c == '-' || c == '_') safe += c;
    }
    if (safe.empty()) safe = "default";
    return dir / ("mg_hook_" + safe + ".txt");
}

HookState load_state(const fs::path& p) {
    HookState st;
    std::ifstream in(p);
    if (in) {
        in >> st.start_step >> st.fail_hash >> st.fail_streak;
    }
    return st;
}

void save_state(const fs::path& p, const HookState& st) {
    std::ofstream out(p, std::ios::trunc);
    if (out) {
        out << st.start_step << "\n" << st.fail_hash << "\n" << st.fail_streak << "\n";
    }
}

bool ends_with(const std::string& s, const std::string& suf) {
    return s.size() >= suf.size() && s.compare(s.size() - suf.size(), suf.size(), suf) == 0;
}

bool starts_with(const std::string& s, const std::string& pre) {
    return s.size() >= pre.size() && s.compare(0, pre.size(), pre) == 0;
}

bool is_word_char(char c) {
    return std::isalnum(static_cast<unsigned char>(c)) || c == '_';
}

bool contains_word(const std::string& hay_low, const std::string& word_low) {
    size_t pos = 0;
    while ((pos = hay_low.find(word_low, pos)) != std::string::npos) {
        bool left_ok = (pos == 0) || !is_word_char(hay_low[pos - 1]);
        size_t end = pos + word_low.size();
        bool right_ok = (end == hay_low.size()) || !is_word_char(hay_low[end]);
        if (left_ok && right_ok) return true;
        pos += 1;
    }
    return false;
}

bool is_secret_path(const std::string& raw_path) {
    std::string p = to_lower(raw_path);
    size_t sep = p.find_last_of("\\/");
    std::string base = (sep == std::string::npos) ? p : p.substr(sep + 1);
    if (base.empty()) return false;
    if (base == ".env") return true;
    if (starts_with(base, ".env.")) {
        std::string suf = base.substr(5);
        if (suf != "example" && suf != "sample" && suf != "template") return true;
    }
    if (ends_with(base, "_cookies.txt") || base == "cookies.sqlite") return true;
    if (base == "id_rsa" || base == "id_ed25519" || base == "id_ecdsa" || base == "id_dsa") return true;
    if (ends_with(base, "-private.pem")) return true;
    if (base.find("recovery-codes") != std::string::npos && ends_with(base, ".txt")) return true;
    return false;
}

bool is_readonly_protected(const std::string& raw_path) {
    const char* env_dirs = std::getenv("AGENT_READONLY_DIRS");
    if (!env_dirs || !*env_dirs) return false;
    std::string p = to_lower(raw_path);
    std::string spec = to_lower(env_dirs);
    size_t start = 0;
    while (start < spec.size()) {
        size_t sep = spec.find(';', start);
        std::string seg = trim(sep == std::string::npos ? spec.substr(start) : spec.substr(start, sep - start));
        if (!seg.empty() && p.find(seg) != std::string::npos) return true;
        if (sep == std::string::npos) break;
        start = sep + 1;
    }
    return false;
}

long long get_max_steps() {
    const char* env_max = std::getenv("AGENT_MAX_STEPS");
    if (!env_max || !*env_max) return 180;
    long long v = std::strtoll(env_max, nullptr, 10);
    return v > 0 ? v : 180;
}

bool is_handoff_exempt_path(const std::string& raw_path) {
    std::string p = to_lower(raw_path);
    return p.find("handoff_snapshot.md") != std::string::npos ||
           p.find("\\brain\\") != std::string::npos ||
           p.find("/brain/") != std::string::npos ||
           p.find("\\temp\\") != std::string::npos ||
           p.find("/temp/") != std::string::npos;
}

bool has_unquoted_ps51_chain(const std::string& cmd) {
    size_t i = 0, n = cmd.size();
    bool in_single = false, in_double = false;
    while (i < n) {
        if (!in_single && !in_double && i + 3 <= n && cmd[i] == '@' &&
            (cmd[i + 1] == '\'' || cmd[i + 1] == '"') &&
            (cmd[i + 2] == '\n' || cmd[i + 2] == '\r')) {
            char q = cmd[i + 1];
            std::string end_tok = std::string("\n") + q + "@";
            size_t end_idx = cmd.find(end_tok, i + 3);
            if (end_idx == std::string::npos) return false;
            i = end_idx + end_tok.size();
            continue;
        }
        char ch = cmd[i];
        if (in_single) {
            if (ch == '\'') {
                if (i + 1 < n && cmd[i + 1] == '\'') { i += 2; continue; }
                in_single = false;
            }
            ++i; continue;
        }
        if (in_double) {
            if ((ch == '`' || ch == '\\') && i + 1 < n) { i += 2; continue; }
            if (ch == '"') in_double = false;
            ++i; continue;
        }
        if (ch == '\'') { in_single = true; ++i; continue; }
        if (ch == '"') { in_double = true; ++i; continue; }
        if (ch == '#') {
            size_t nl = cmd.find('\n', i);
            if (nl == std::string::npos) break;
            i = nl + 1; continue;
        }
        if (i + 1 < n && ((ch == '&' && cmd[i + 1] == '&') || (ch == '|' && cmd[i + 1] == '|'))) {
            return true;
        }
        ++i;
    }
    return false;
}

bool is_test_command(const std::string& low) {
    return contains_word(low, "pytest") || low.find("unittest") != std::string::npos ||
           low.find("cargo test") != std::string::npos || low.find("npm test") != std::string::npos ||
           low.find("node --test") != std::string::npos || low.find("godot --headless") != std::string::npos;
}

std::string normalize_cmd_for_hash(const std::string& low) {
    const std::string pfx = "$env:pythonutf8='1'; $env:no_proxy='127.0.0.1,localhost';";
    if (starts_with(low, pfx)) return trim(low.substr(pfx.size()));
    return low;
}

bool is_cmd_secret_read(const std::string& low) {
    const char* readers[] = {"cat", "type", "get-content", "gc", "more", "head", "tail"};
    bool has_reader = false;
    for (const char* r : readers) {
        if (contains_word(low, r)) { has_reader = true; break; }
    }
    if (!has_reader) return false;
    const char* toks[] = {"_cookies.txt", "cookies.sqlite", "id_rsa", "id_ed25519", "-private.pem", "recovery-codes"};
    for (const char* t : toks) {
        if (low.find(t) != std::string::npos) return true;
    }
    size_t pos = 0;
    while ((pos = low.find(".env", pos)) != std::string::npos) {
        bool left_ok = (pos == 0) || std::isspace(static_cast<unsigned char>(low[pos - 1])) ||
                       low[pos - 1] == '\\' || low[pos - 1] == '/' || low[pos - 1] == '"' || low[pos - 1] == '\'';
        if (left_ok) {
            std::string rest = low.substr(pos + 4);
            if (!starts_with(rest, ".example") && !starts_with(rest, ".sample") && !starts_with(rest, ".template")) {
                return true;
            }
        }
        pos += 4;
    }
    return false;
}

bool is_foreground_server(const std::string& low, bool is_daemon) {
    if (is_daemon) return false;
    if (low.find("http.server") != std::string::npos) return true;
    if (low.find("npx serve") != std::string::npos) return true;
    if (low.find("npm run dev") != std::string::npos) return true;
    if (contains_word(low, "vite") && low.find("vite build") == std::string::npos) return true;
    return false;
}

int emit_allow() {
    std::cout << "{\"decision\":\"allow\"}\n";
    return 0;
}

int emit_deny(const std::string& reason) {
    std::cout << "{\"decision\":\"deny\",\"reason\":\"" << json_escape(reason) << "\"}\n";
    return 0;
}

}  // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::ostringstream ss;
    ss << std::cin.rdbuf();
    std::string raw = ss.str();
    if (trim(raw).empty()) return emit_allow();

    JVal root;
    JParser parser(raw);
    if (!parser.parse(root) || root.type != JVal::J_OBJ) return emit_allow();

    std::string event_name = root.get("hookEventName") ? to_lower(root.get("hookEventName")->as_str()) : "pretooluse";
    std::string conv_id = root.get("conversationId") ? root.get("conversationId")->as_str() : "default";
    long long step_idx = (root.get("stepIdx") && root.get("stepIdx")->type == JVal::J_NUM) ? root.get("stepIdx")->num : -1;

    const JVal* tc = root.get("toolCall");
    std::string tool_name = (tc && tc->get("name")) ? to_lower(tc->get("name")->as_str()) : "";
    if (starts_with(tool_name, "mcp_fn_")) tool_name = tool_name.substr(7);
    const JVal* args = tc ? tc->get("args") : nullptr;

    fs::path st_path = state_file_path(conv_id);
    HookState st = load_state(st_path);

    if (event_name == "posttooluse") {
        if (tool_name == "run_command" && args) {
            std::string cmd = args->get("CommandLine") ? args->get("CommandLine")->as_str()
                                                       : (args->get("command") ? args->get("command")->as_str() : "");
            std::string cmd_trim = trim(cmd);
            std::string low = to_lower(cmd_trim);
            std::string err = root.get("error") ? trim(root.get("error")->as_str()) : "";
            if (is_test_command(low)) {
                uint64_t h = fnv1a64(normalize_cmd_for_hash(low));
                if (!err.empty()) {
                    if (st.fail_hash == h) st.fail_streak += 1;
                    else { st.fail_hash = h; st.fail_streak = 1; }
                } else if (st.fail_hash == h) {
                    st.fail_streak = 0;
                }
                save_state(st_path, st);
            }
        }
        std::cout << "{}\n";
        return 0;
    }

    if (step_idx >= 0) {
        if (st.start_step < 0 || step_idx < st.start_step) {
            st.start_step = step_idx;
            save_state(st_path, st);
        }
    }
    long long delta_steps = (step_idx >= 0 && st.start_step >= 0) ? (step_idx - st.start_step) : 0;

    if (tool_name == "read_file" || tool_name == "write_file" || tool_name == "edit_file") {
        std::string target_path = args ? (args->get("Path") ? args->get("Path")->as_str()
                                                           : (args->get("path") ? args->get("path")->as_str() : "")) : "";
        if (!target_path.empty()) {
            if (is_secret_path(target_path)) {
                return emit_deny("[Agent Guard] Blocked access to secret credential/cookie/key file.");
            }
            if (tool_name != "read_file") {
                if (is_readonly_protected(target_path)) {
                    return emit_deny("[Agent Guard] Blocked write to protected path matched by AGENT_READONLY_DIRS.");
                }
                if (delta_steps >= get_max_steps() && !is_handoff_exempt_path(target_path)) {
                    return emit_deny("[Agent Guard] Session step budget delta_steps >= 180 reached. Write HANDOFF_SNAPSHOT.md and start a fresh session.");
                }
            }
        }
        return emit_allow();
    }

    if (tool_name == "run_command" && args) {
        std::string cmd = args->get("CommandLine") ? args->get("CommandLine")->as_str()
                                                   : (args->get("command") ? args->get("command")->as_str() : "");
        std::string cmd_trim = trim(cmd);
        std::string low = to_lower(cmd_trim);
        bool is_daemon = args->get("IsDaemon") && args->get("IsDaemon")->type == JVal::J_BOOL && args->get("IsDaemon")->b;

        if (is_cmd_secret_read(low)) {
            return emit_deny("[Agent Guard] Blocked terminal command reading .env / cookies / private key / recovery codes.");
        }
        if ((low.find("python_embeded") != std::string::npos || low.find("c:\\ai\\venv") != std::string::npos ||
             low.find("c:/ai/venv") != std::string::npos) &&
            contains_word(low, "pip") && contains_word(low, "install")) {
            return emit_deny("[Agent Guard] Blocked pip install into ComfyUI python_embeded or C:\\AI\\venv.");
        }
        if ((contains_word(low, "remove-item") || contains_word(low, "rm") || contains_word(low, "rmdir") ||
             contains_word(low, "rd") || contains_word(low, "del") || contains_word(low, "erase")) &&
            (low.find("-recurse") != std::string::npos || low.find(" -r ") != std::string::npos ||
             low.find(" -rf ") != std::string::npos || ends_with(low, " -r") || ends_with(low, " -rf") ||
             low.find(" /s ") != std::string::npos || ends_with(low, " /s")) &&
            (low.find("d:\\") != std::string::npos || low.find("d:/") != std::string::npos)) {
            return emit_deny("[Agent Guard] Blocked recursive deletion targeting external D:\\ drive.");
        }
        if (contains_word(low, "get-content") && contains_word(low, "set-content") &&
            low.find("-encoding utf8") == std::string::npos && low.find("-encoding 'utf8'") == std::string::npos &&
            low.find("-encoding \"utf8\"") == std::string::npos) {
            return emit_deny("[Agent Guard] Blocked Get-Content | Set-Content without -Encoding utf8.");
        }
        if (contains_word(low, "ffmpeg") &&
            (low.find("-f gdigrab") != std::string::npos || low.find("-f ddagrab") != std::string::npos)) {
            return emit_deny("[Agent Guard] Blocked ffmpeg gdigrab/ddagrab desktop capture.");
        }
        if (has_unquoted_ps51_chain(cmd)) {
            return emit_deny("[Agent Guard] Windows PowerShell 5.1 does not support unquoted && or ||; use ';' or a script file.");
        }
        if (is_foreground_server(low, is_daemon)) {
            return emit_deny("[Agent Guard] Foreground dev server without IsDaemon:true will block until timeout.");
        }
        if (is_test_command(low) && st.fail_hash == fnv1a64(normalize_cmd_for_hash(low)) && st.fail_streak >= 2) {
            return emit_deny("[Agent Guard] 2-Strike circuit breaker: identical test command failed twice consecutively. Re-check root cause.");
        }
        if (cmd.find("PYTHONUTF8") == std::string::npos && cmd.find("pythonutf8") == std::string::npos) {
            std::string patched = "$env:PYTHONUTF8='1'; $env:NO_PROXY='127.0.0.1,localhost'; " + cmd;
            std::cout << "{\"decision\":\"allow\",\"overwrite\":{\"CommandLine\":\"" << json_escape(patched) << "\"}}\n";
            return 0;
        }
    }

    return emit_allow();
}
