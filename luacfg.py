"""
Reading and writing DCS World MonitorSetup .lua files.

A MonitorSetup file is a small Lua script. This module contains a tiny Lua
subset interpreter that is good enough for the files people actually write:

  * assignments   NAME = { x = 1; y = 2; width = 3; height = 4; }
  * Viewports = { Center = { ... } }
  * arithmetic    x = 2560 + 85,  width = Viewports.Center.width / 2
  * function reconfigure_for_unit(unit_type) if/elseif/else ... end end

The parsed result is turned into a simple, JSON-friendly model:

    {
      "name": "BAR",
      "description": "BAR",
      "center": {"x":0,"y":0,"width":2560,"height":1440},
      "ui": None | {...},              # None = UI uses the main viewport
      "profiles": [
          {"units": [], "exports": {...}},              # default profile
          {"units": ["F-15ESE"], "exports": {...}},     # per-module profile
      ]
    }
"""

import re
import datetime

UI_NAMES = ("Gui", "UIMainView", "GU_MAIN_VIEWPORT")
IGNORED_GLOBALS = {"_", "name", "Description", "Viewports", "displays"} | set(UI_NAMES)

# --------------------------------------------------------------------------
# Known modules and their default (native) exported viewport names.
# Sources: jonsky7's "Multi monitor MFCD display export set-up guide" (ED forums topic 258724),
# the Heatblur F-4E manual, the Helios project's viewport patches (which show what is native and
# what only Helios adds), a published scan of the modules' try_find_assigned_viewport calls
# (RigReady docs/research/dcs.md) and the A-4E-C / UH-60L community repositories.
# Names that only exist after Helios patching are deliberately NOT listed.
# Suggestions only - the "Find all exports in my DCS install" scan and "+ Custom" add more.
#
#   (label, [unit types], [export names], {export: alternative name})
# --------------------------------------------------------------------------
MODULE_GROUPS = [
    ("A-10A Warthog (FC3)", ["A-10A"], ["RIGHT_MFCD"], {}),
    ("A-10C / A-10C II Warthog", ["A-10C", "A-10C_2"], ["LEFT_MFCD", "RIGHT_MFCD"], {}),
    ("AH-64D Apache", ["AH-64D_BLK_II"], ["LEFT_MFCD", "RIGHT_MFCD", "TEDAC"], {"TEDAC": "CENTER_MFCD"}),
    ("AJS-37 Viggen", ["AJS37"], ["VIGGEN_RADAR", "VIGGEN_NAV", "VIGGEN_WAYPOINT"], {}),
    ("AV-8B Harrier", ["AV8BNA"], ["LEFT_MFCD", "RIGHT_MFCD"], {}),
    ("C-130J-30 Hercules", ["C-130J-30"],
     ["C130J_HDD_1", "C130J_HDD_2", "C130J_HDD_3", "C130J_HDD_4", "C130J_PILOT_CNI", "C130J_COPILOT_CNI",
      "C130J_AC_CNI", "C130J_CNBP", "C130J_PILOT_AMU_LEFT", "C130J_PILOT_AMU_RIGHT",
      "C130J_COPILOT_AMU_LEFT", "C130J_COPILOT_AMU_RIGHT", "C130J_PILOT_AMU", "C130J_COPILOT_AMU"],
     {"C130J_HDD_1": "LEFT_MFCD", "C130J_HDD_2": "RIGHT_MFCD", "C130J_HDD_4": "CENTER_MFCD"}),
    ("CH-47F Chinook", ["CH-47Fbl1"],
     ["LEFT_MFCD", "RIGHT_MFCD", "CENTER_MFCD", "LEFT_CDU", "RIGHT_CDU", "CLOCK", "LEFT_SFD", "RIGHT_SFD"],
     {"LEFT_SFD": "SFD", "RIGHT_SFD": "SFD"}),
    # Heatblur F-4E manual (f4.manuals.heatblur.se/dcs/screen_export.html). No Jester menu export exists.
    # The DSCG screens only render when F4E_Dscg_Tv is exported too (1x1 px is enough).
    ("F-4E Phantom II", ["F-4E-45MC"],
     ["F4E_Dscg_Pilot", "F4E_Dscg_Wso", "F4E_HeadUpDisplay", "F4E_Rwr", "F4E_Dscg_Tv"], {}),
    ("F-5E Tiger II", ["F-5E-3", "F-5E-3_FC"], ["RIGHT_MFCD"], {}),
    # Unit name from CoreMods\aircraft\F-104\F-104G.lua. Export names are not known yet: the scan
    # adds any it finds in Mods\aircraft once the flyable module is installed.
    ("F-104G Starfighter", ["F-104G"], [], {}),
    ("F-14 Tomcat (all variants)", ["F-14A-95-GR", "F-14A-135-GR-Early", "F-14A-135-GR", "F-14B", "F-14BU"],
     ["F14_VDI", "F14_HSD", "F14_DDD", "F14_TID", "F14_ECMD", "F14_CDNU", "F14_ALE47",
      "F14_UHF_ARC159", "F14_VHF_ARC182", "F14_JESTER_MENU"], {}),
    ("F-15C Eagle (FC3)", ["F-15C"], ["LEFT_MFCD", "RIGHT_MFCD"], {}),
    ("F-15E Strike Eagle", ["F-15ESE"],
     ["LEFT_MFCD", "CENTER_MFCD", "RIGHT_MFCD", "UFC", "OUTER_LEFT_MFCD", "OUTER_RIGHT_MFCD"], {}),
    ("F-16C Viper", ["F-16C_50"], ["LEFT_MFCD", "RIGHT_MFCD", "EHSI"], {}),
    ("F/A-18C Hornet", ["FA-18C_hornet"], ["LEFT_MFCD", "RIGHT_MFCD", "CENTER_MFCD"], {}),
    ("JF-17 Thunder", ["JF-17"],
     ["JF17_LEFT_MFCD", "JF17_RIGHT_MFCD", "JF17_CENTER_MFCD", "JF17_HUD_DUP", "JF17_CLOCK_WIN1",
      "JF17_CLOCK_WIN2", "JF17_RADIO", "JF17_UFCP_1", "JF17_UFCP_2", "JF17_UFCP_3", "JF17_UFCP_4"],
     {"JF17_LEFT_MFCD": "LEFT_MFCD", "JF17_RIGHT_MFCD": "RIGHT_MFCD", "JF17_CENTER_MFCD": "CENTER_MFCD",
      "JF17_HUD_DUP": "HUD_DUP", "JF17_CLOCK_WIN1": "CLOCK_WIN1", "JF17_CLOCK_WIN2": "CLOCK_WIN2",
      "JF17_RADIO": "RADIO", "JF17_UFCP_1": "UFCP_1", "JF17_UFCP_2": "UFCP_2", "JF17_UFCP_3": "UFCP_3",
      "JF17_UFCP_4": "UFCP_4"}),
    ("Ka-50 Black Shark (2 / III)", ["Ka-50", "Ka-50_3"], ["Shkval", "ABRIS"],
     {"Shkval": "LEFT_MFCD", "ABRIS": "RIGHT_MFCD"}),
    ("M-2000C Mirage", ["M-2000C"], ["M2K_RWR", "RIGHT_MFCD"], {}),
    ("MiG-21bis Fishbed", ["MiG-21Bis"], ["RP22"], {"RP22": "RIGHT_MFCD"}),
    ("MiG-29A Fulcrum (full fidelity)", ["MiG-29A"], ["MIG29_HDD"], {"MIG29_HDD": "RIGHT_MFCD"}),
    ("MiG-29 Fulcrum (FC3)", ["MiG-29S", "MiG-29G"], ["LEFT_MFCD", "RIGHT_MFCD"], {}),
    ("Mirage F1 (all variants)", ["Mirage-F1BE", "Mirage-F1CE", "Mirage-F1EE", "Mirage-F1M"],
     ["LEFT_MFCD", "RIGHT_MFCD", "ALR300"], {}),
    ("SA342 Gazelle (all variants)", ["SA342M", "SA342L", "SA342Mistral", "SA342Minigun"],
     ["SA342_TV", "GazelleRWR"], {}),
    # community mods (names read from the mod's own scripts)
    ("A-4E Skyhawk (community mod)", ["A-4E-C"], ["A4E_RADAR"], {"A4E_RADAR": "RIGHT_MFCD"}),
    # modules without any native exportable screen (checked in their scripts; Helios patches add them)
    ("UH-1H Huey - no native exports", ["UH-1H"], [], {}),
    ("Mi-24P Hind - no native exports", ["Mi-24P"], [], {}),
    ("OH-58D Kiowa Warrior - no native exports", ["OH58D"], [], {}),
    ("UH-60L Black Hawk (community mod) - no native exports", ["UH-60L"], [], {}),
    ("Su-25 / Su-25T Frogfoot (FC3)", ["Su-25", "Su-25T"], ["RIGHT_MFCD"], {}),
    ("Su-27 Flanker (FC3)", ["Su-27"], ["LEFT_MFCD", "RIGHT_MFCD"], {}),
    ("Su-33 Flanker-D (FC3)", ["Su-33"], ["LEFT_MFCD", "RIGHT_MFCD"], {}),
]

MODULES = {}             # unit type -> (label, exports, aliases)
ALL_KNOWN_EXPORTS = []
SCANNED = set()          # export names found in the user's own DCS install (see dcsscan.py)


def _rebuild_index():
    global ALL_KNOWN_EXPORTS
    MODULES.clear()
    for lbl, units, exports, alias in MODULE_GROUPS:
        for u in units:
            MODULES[u] = (lbl, exports, alias)
    ALL_KNOWN_EXPORTS = sorted({n for g in MODULE_GROUPS for n in g[2]} |
                               {a for g in MODULE_GROUPS for a in g[3].values()})


_rebuild_index()


def apply_scan(entries):
    """Add what dcsscan found in the installed aircraft to the catalog.
    Returns {unit label: [new export names]} for names the catalog did not have yet."""
    new = {}
    for e in entries:
        units, exports = e.get("units") or [], e.get("exports") or []
        if not units or not exports:
            continue
        SCANNED.update(exports)
        groups = [g for g in MODULE_GROUPS if set(g[1]) & set(units)]
        if groups:
            for g in groups:
                known = set(g[2]) | set(g[3].values())
                for n in exports:
                    if n not in known:
                        g[2].append(n)
                        known.add(n)
                        new.setdefault(g[0], []).append(n)
                missing_units = [u for u in units if not any(u in x[1] for x in MODULE_GROUPS)]
                if missing_units and g is groups[0]:
                    g[1].extend(missing_units)
        else:
            label = f"{e.get('label') or units[0]} (found in your DCS)"
            MODULE_GROUPS.append((label, list(units), list(exports), {}))
            new[label] = list(exports)
    MODULE_GROUPS.sort(key=lambda g: g[0].lower())
    _rebuild_index()
    return new


# Modules that are no longer sold or supported. The tool offers to strip them from a config.
# unit types, and export names only that module uses (shared names like LEFT_MFCD are kept).
RETIRED = {
    "F-15E": {"units": ["F-15ESE"], "exports": ["OUTER_LEFT_MFCD", "OUTER_RIGHT_MFCD", "UFC"]},
}


def retired_content(cfg, key):
    """What a config contains of a retired module: (profiles, export names). Empty when nothing."""
    r = RETIRED[key]
    units = set(r["units"])
    profiles = [p for p in cfg["profiles"] if p["units"] and set(p["units"]) & units]
    names = sorted({n for p in cfg["profiles"] for n in p["exports"] if n in r["exports"]})
    return profiles, names


def remove_retired(cfg, key):
    """Remove a retired module from a config. Returns a short summary of what was removed."""
    r = RETIRED[key]
    units = set(r["units"])
    removed_profiles, removed_units = 0, []
    keep = []
    for p in cfg["profiles"]:
        if p["units"] and set(p["units"]) & units:
            left = [u for u in p["units"] if u not in units]
            removed_units += [u for u in p["units"] if u in units]
            if left:                       # module group shared with other aircraft: keep those
                p["units"] = left
                keep.append(p)
            else:
                removed_profiles += 1
        else:
            keep.append(p)
    cfg["profiles"] = keep
    removed_exports = set()
    for p in cfg["profiles"]:
        for n in list(p["exports"]):
            if n in r["exports"]:
                del p["exports"][n]
                removed_exports.add(n)
    return {"profiles": removed_profiles, "units": sorted(set(removed_units)), "exports": sorted(removed_exports)}


def module_exports(units):
    """All export names (incl. alternative names) known for these unit types; None if no unit is known."""
    known = [u for u in units if u in MODULES]
    if not known:
        return None
    out = set()
    for u in known:
        out |= set(MODULES[u][1]) | set(MODULES[u][2].values())
    return out


def group_label(group):
    lbl, units = group[0], group[1]
    return f"{lbl}  [{', '.join(units)}]"


def module_label(unit):
    if unit in MODULES:
        return f"{MODULES[unit][0]}  [{unit}]"
    return unit


def units_label(units):
    """Label for a list of unit types, collapsing a complete group into its name."""
    for g in MODULE_GROUPS:
        if sorted(g[1]) == sorted(units) and len(units) > 1:
            return f"{g[0]}  [{len(units)} types]"
    return ", ".join(module_label(u) for u in units)


def suggested_exports(units):
    out = []
    for u in units:
        for n in MODULES.get(u, (None, [], {}))[1]:
            if n not in out:
                out.append(n)
    return out


def export_alias(units, name):
    for u in units:
        a = MODULES.get(u, (None, [], {}))[2].get(name)
        if a:
            return a
    return None


def rect(x, y, w, h):
    return {"x": int(round(x)), "y": int(round(y)), "width": int(round(w)), "height": int(round(h))}


def new_config(name="MyMonitors", center=None):
    return {
        "name": name,
        "description": name,
        "center": center or rect(0, 0, 2560, 1440),
        "ui": None,
        "profiles": [{"units": [], "exports": {}}],
        "displays": None,
    }


# --------------------------------------------------------------------------
# Tokenizer
# --------------------------------------------------------------------------
class LuaParseError(Exception):
    pass


_TOKEN_RE = re.compile(r"""
     (?P<ws>\s+)
    |(?P<lcomment>--\[(?P<eq>=*)\[.*?\](?P=eq)\])
    |(?P<comment>--[^\n]*)
    |(?P<lstring>\[(?P<eq2>=*)\[.*?\](?P=eq2)\])
    |(?P<number>0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
    |(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
    |(?P<name>[A-Za-z_][A-Za-z0-9_]*)
    |(?P<op>==|~=|<=|>=|\.\.\.|\.\.|[=+\-*/%^#<>(){}\[\];:,.])
""", re.S | re.X)

KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto",
            "if", "in", "local", "nil", "not", "or", "repeat", "return", "then", "true",
            "until", "while"}


def _unescape(s):
    body = s[1:-1]
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)


def tokenize(src):
    toks = []
    pos, line = 0, 1
    while pos < len(src):
        m = _TOKEN_RE.match(src, pos)
        if not m:
            raise LuaParseError(f"line {line}: unexpected character {src[pos]!r}")
        kind = m.lastgroup
        text = m.group(0)
        if kind in ("eq", "eq2"):
            kind = "lcomment" if text.startswith("--") else "lstring"
        if kind == "number":
            toks.append(("num", float(int(text, 16)) if text.lower().startswith("0x") else float(text), line))
        elif kind == "string":
            toks.append(("str", _unescape(text), line))
        elif kind == "lstring":
            inner = re.match(r"\[(=*)\[(.*)\]\1\]", text, re.S).group(2)
            toks.append(("str", inner, line))
        elif kind == "name":
            toks.append(("kw" if text in KEYWORDS else "name", text, line))
        elif kind == "op":
            toks.append(("op", text, line))
        line += text.count("\n")
        pos = m.end()
    toks.append(("eof", None, line))
    return toks


# --------------------------------------------------------------------------
# Mini interpreter
# --------------------------------------------------------------------------
class Unknown:
    """A value we could not evaluate (e.g. a call to an unknown function)."""
    def __init__(self, why=""):
        self.why = why

    def __repr__(self):
        return f"<unknown {self.why}>"


class _Func:
    pass


NIL = object()


def _arith(op, a, b):
    if isinstance(a, Unknown) or isinstance(b, Unknown):
        return a if isinstance(a, Unknown) else b
    if op == "..":
        return f"{a}{b}"
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return Unknown(f"arithmetic on non-number ({a!r} {op} {b!r})")
    try:
        return {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else Unknown("division by zero"),
                "%": a % b if b else Unknown("modulo by zero"), "^": a ** b}[op]
    except Exception as e:  # pragma: no cover
        return Unknown(str(e))


class _Parser:
    def __init__(self, toks, env):
        self.t = toks
        self.i = 0
        self.globals = env          # name -> value
        self.top_assigned = []      # names assigned at top level, in order
        self.branches = []          # list of (units, {name: value})
        self.else_branch = None
        self.warnings = []

    # -- token helpers
    def peek(self, k=0):
        return self.t[self.i + k]

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def check(self, kind, val=None):
        tok = self.peek()
        return tok[0] == kind and (val is None or tok[1] == val)

    def accept(self, kind, val=None):
        if self.check(kind, val):
            return self.next()
        return None

    def expect(self, kind, val=None):
        tok = self.next()
        if tok[0] != kind or (val is not None and tok[1] != val):
            raise LuaParseError(f"line {tok[2]}: expected {val or kind}, got {tok[1]!r}")
        return tok

    # -- blocks
    def chunk(self):
        self.block(scope=None, terms=("eof",))

    def block(self, scope, terms):
        """scope: None for top level, or dict for a reconfigure_for_unit branch."""
        prev, self.cur_scope = self.cur_scope, scope
        try:
            self._block(scope, terms)
        finally:
            self.cur_scope = prev

    def _block(self, scope, terms):
        while True:
            tok = self.peek()
            if tok[0] == "eof" or (tok[0] == "kw" and tok[1] in terms):
                return
            self.statement(scope)

    def statement(self, scope):
        tok = self.peek()
        if tok[0] == "op" and tok[1] == ";":
            self.next()
            return
        if tok[0] == "kw":
            kw = tok[1]
            if kw == "local":
                self.next()
                if self.check("kw", "function"):
                    self.next()
                    self.expect("name")
                    self.skip_funcbody()
                    return
                self.assignment(scope)
                return
            if kw == "function":
                self.next()
                fname = self.expect("name")[1]
                while self.accept("op", ".") or self.accept("op", ":"):
                    fname += "." + self.expect("name")[1]
                if fname == "reconfigure_for_unit":
                    self.reconfigure_body()
                else:
                    self.skip_funcbody()
                    self.globals[fname] = _Func()
                return
            if kw == "if":
                if scope is None and not self.in_reconf:
                    self.warnings.append(f"line {tok[2]}: top-level 'if' ignored")
                    self.skip_if()
                    return
                self.if_statement(scope)
                return
            if kw == "return":
                self.next()
                if not (self.check("kw", "end") or self.check("eof")):
                    self.expr()
                return
            if kw in ("do", "while", "for", "repeat"):
                self.warnings.append(f"line {tok[2]}: '{kw}' block ignored")
                self.skip_generic_block()
                return
            raise LuaParseError(f"line {tok[2]}: unexpected keyword {kw!r}")
        if tok[0] == "name":
            # call or assignment
            save = self.i
            self.next()
            while self.check("op", ".") or self.check("op", "["):
                if self.accept("op", "."):
                    self.expect("name")
                else:
                    self.next()
                    self.expr()
                    self.expect("op", "]")
            if self.check("op", "=") or self.check("op", ","):
                self.i = save
                self.assignment(scope)
                return
            self.i = save
            self.expr()  # function call statement, value ignored
            return
        raise LuaParseError(f"line {tok[2]}: unexpected {tok[1]!r}")

    in_reconf = False
    cur_scope = None

    def assignment(self, scope):
        line = self.peek()[2]
        path = [self.expect("name")[1]]
        while True:
            if self.accept("op", "."):
                path.append(self.expect("name")[1])
            elif self.accept("op", "["):
                path.append(self.expr())
                self.expect("op", "]")
            else:
                break
        if self.check("op", ","):
            raise LuaParseError(f"line {line}: multiple assignment is not supported")
        self.expect("op", "=")
        val = self.expr()
        target = scope if scope is not None else self.globals
        if len(path) == 1:
            name = path[0]
            if scope is not None:
                scope[name] = val
            else:
                self.globals[name] = val
                if name not in self.top_assigned:
                    self.top_assigned.append(name)
            return
        # dotted assignment: Viewports.Center.x = 10
        base = scope.get(path[0], self.globals.get(path[0])) if scope is not None else self.globals.get(path[0])
        obj = base
        for key in path[1:-1]:
            if not isinstance(obj, dict):
                obj = None
                break
            obj = obj.get(key)
        if isinstance(obj, dict):
            obj[path[-1]] = val
        else:
            self.warnings.append(f"line {line}: could not assign {'.'.join(map(str, path))}")

    def reconfigure_body(self):
        self.expect("op", "(")
        while not self.accept("op", ")"):
            self.next()
        self.in_reconf = True
        scope = {}
        self.block(scope=scope, terms=("end",))
        self.expect("kw", "end")
        self.in_reconf = False
        # statements directly in the function body (outside if) apply to all
        for k, v in scope.items():
            self.globals.setdefault("__reconf_common__", {})[k] = v

    def if_statement(self, scope):
        self.expect("kw", "if")
        while True:
            units = []
            # condition: collect string literals up to 'then'
            while not self.check("kw", "then"):
                tok = self.next()
                if tok[0] == "eof":
                    raise LuaParseError("unterminated if")
                if tok[0] == "str":
                    units.append(tok[1])
            self.expect("kw", "then")
            branch = {}
            self.block(scope=branch, terms=("elseif", "else", "end"))
            self.branches.append((units, branch))
            if self.accept("kw", "elseif"):
                continue
            if self.accept("kw", "else"):
                branch = {}
                self.block(scope=branch, terms=("end",))
                self.else_branch = branch
            self.expect("kw", "end")
            return

    # -- skipping
    def skip_funcbody(self):
        self.expect("op", "(")
        while not self.accept("op", ")"):
            self.next()
        self._skip_until_end(1)

    def skip_if(self):
        self.next()
        self._skip_until_end(1)

    def skip_generic_block(self):
        kw = self.next()[1]
        if kw == "repeat":
            depth = 1
            while depth:
                tok = self.next()
                if tok[0] == "eof":
                    raise LuaParseError("unterminated repeat")
                if tok[0] == "kw" and tok[1] == "repeat":
                    depth += 1
                elif tok[0] == "kw" and tok[1] == "until":
                    depth -= 1
            self.expr()
            return
        self._skip_until_end(1)

    def _skip_until_end(self, depth):
        while depth:
            tok = self.next()
            if tok[0] == "eof":
                raise LuaParseError("missing 'end'")
            if tok[0] == "kw":
                if tok[1] in ("function", "if", "do"):
                    depth += 1
                elif tok[1] == "end":
                    depth -= 1

    # -- expressions
    def expr(self):
        left = self.and_expr()
        while self.accept("kw", "or"):
            right = self.and_expr()
            left = left if left not in (NIL, False) and not isinstance(left, Unknown) else right
        return left

    def and_expr(self):
        left = self.cmp_expr()
        while self.accept("kw", "and"):
            right = self.cmp_expr()
            left = right if left not in (NIL, False) else left
        return left

    def cmp_expr(self):
        left = self.concat_expr()
        while self.peek()[0] == "op" and self.peek()[1] in ("==", "~=", "<", ">", "<=", ">="):
            self.next()
            self.concat_expr()
            left = Unknown("comparison")
        return left

    def concat_expr(self):
        left = self.add_expr()
        if self.accept("op", ".."):
            right = self.concat_expr()
            return _arith("..", left, right)
        return left

    def add_expr(self):
        left = self.mul_expr()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.next()[1]
            left = _arith(op, left, self.mul_expr())
        return left

    def mul_expr(self):
        left = self.unary()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/", "%"):
            op = self.next()[1]
            left = _arith(op, left, self.unary())
        return left

    def unary(self):
        if self.accept("op", "-"):
            v = self.unary()
            return -v if isinstance(v, (int, float)) else Unknown("unary minus")
        if self.accept("kw", "not"):
            self.unary()
            return Unknown("not")
        if self.accept("op", "#"):
            self.unary()
            return Unknown("length")
        v = self.primary()
        if self.accept("op", "^"):
            v = _arith("^", v, self.unary())
        return v

    def primary(self):
        tok = self.next()
        k, v, line = tok
        if k == "num":
            return int(v) if float(v).is_integer() else v
        if k == "str":
            return v
        if k == "kw":
            if v == "nil":
                return NIL
            if v == "true":
                return True
            if v == "false":
                return False
            if v == "function":
                self.skip_funcbody()
                return _Func()
            raise LuaParseError(f"line {line}: unexpected {v!r} in expression")
        if k == "op" and v == "{":
            return self.table()
        if k == "op" and v == "(":
            val = self.expr()
            self.expect("op", ")")
            return self.suffixes(val, None)
        if k == "name":
            return self.suffixes(self.lookup(v), v)
        raise LuaParseError(f"line {line}: unexpected {v!r} in expression")

    def lookup(self, name):
        if self.cur_scope is not None and name in self.cur_scope:
            return self.cur_scope[name]
        if name in self.globals:
            return self.globals[name]
        return Unknown(f"undefined variable {name}")

    def suffixes(self, val, name):
        while True:
            if self.accept("op", "."):
                key = self.expect("name")[1]
                val = val.get(key, Unknown(f"missing field {key}")) if isinstance(val, dict) else Unknown(f".{key}")
                name = None
            elif self.check("op", "["):
                self.next()
                key = self.expr()
                self.expect("op", "]")
                val = val.get(key, Unknown("missing field")) if isinstance(val, dict) else Unknown("index")
                name = None
            elif self.check("op", "(") or self.check("str") or self.check("op", "{"):
                args = self.call_args()
                if name == "_" and args:
                    val = args[0]
                else:
                    val = Unknown(f"call to {name or 'function'}()")
                name = None
            elif self.check("op", ":"):
                self.next()
                self.expect("name")
                self.call_args()
                val = Unknown("method call")
            else:
                return val

    def call_args(self):
        if self.check("str"):
            return [self.next()[1]]
        if self.accept("op", "{"):
            return [self.table()]
        self.expect("op", "(")
        args = []
        if not self.accept("op", ")"):
            args.append(self.expr())
            while self.accept("op", ","):
                args.append(self.expr())
            self.expect("op", ")")
        return args

    def table(self):
        t = {}
        idx = 1
        while not self.accept("op", "}"):
            if self.check("name") and self.peek(1)[0] == "op" and self.peek(1)[1] == "=":
                key = self.next()[1]
                self.next()
                t[key] = self.expr()
            elif self.check("op", "["):
                self.next()
                key = self.expr()
                self.expect("op", "]")
                self.expect("op", "=")
                t[key] = self.expr()
            else:
                t[idx] = self.expr()
                idx += 1
            if not (self.accept("op", ",") or self.accept("op", ";")):
                self.expect("op", "}")
                break
        return t


def _as_rect(val):
    if not isinstance(val, dict):
        return None
    keys = ("x", "y", "width", "height")
    if not all(k in val for k in keys):
        return None
    if not all(isinstance(val[k], (int, float)) for k in keys):
        return None
    return rect(val["x"], val["y"], val["width"], val["height"])


def _bad_rect_reason(name, val):
    if not isinstance(val, dict):
        return None
    if all(k in val for k in ("x", "y", "width", "height")):
        bad = [f"{k}={val[k]!r}" for k in ("x", "y", "width", "height") if not isinstance(val[k], (int, float))]
        if bad:
            return f"{name}: could not evaluate {', '.join(bad)}"
    return None


def parse(src, screen=None):
    """Parse MonitorSetup Lua source. Returns (config, warnings)."""
    env = {}
    if screen:
        env["screen"] = {"width": screen[0], "height": screen[1]}
    p = _Parser(tokenize(src), env)
    p.chunk()
    g = p.globals
    warnings = list(p.warnings)

    name = g.get("name") if isinstance(g.get("name"), str) else "Imported"
    desc = g.get("Description") if isinstance(g.get("Description"), str) else name

    center = None
    vps = g.get("Viewports")
    if isinstance(vps, dict):
        center = _as_rect(vps.get("Center"))
        if center is None:
            for v in vps.values():
                center = _as_rect(v)
                if center:
                    break
    if center is None:
        warnings.append("No Viewports.Center found - using 2560x1440 at 0,0")
        center = rect(0, 0, 2560, 1440)

    ui = None
    for n in ("UIMainView", "GU_MAIN_VIEWPORT", "Gui"):
        r = _as_rect(g.get(n))
        if r:
            ui = None if r == center else r
            break

    def collect(d):
        out = {}
        for k, v in d.items():
            if not isinstance(k, str) or k in IGNORED_GLOBALS or k.startswith("__"):
                continue
            r = _as_rect(v)
            if r:
                out[k] = r
            else:
                why = _bad_rect_reason(k, v)
                if why:
                    warnings.append(why)
        return out

    default = collect({k: g[k] for k in p.top_assigned})
    default.update(collect(g.get("__reconf_common__", {})))
    if p.else_branch is not None:
        default.update(collect(p.else_branch))

    profiles = [{"units": [], "exports": default}]
    for units, branch in p.branches:
        if not units:
            warnings.append("An if-branch without unit names was ignored")
            continue
        profiles.append({"units": units, "exports": collect(branch)})

    displays = None
    if isinstance(g.get("displays"), dict):
        displays = [r for r in (_as_rect(v) for v in g["displays"].values()) if r] or None

    cfg = {"name": name, "description": desc, "center": center, "ui": ui, "profiles": profiles,
           "displays": displays}
    return cfg, warnings


def parse_file(path, screen=None):
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return parse(f.read(), screen)


# --------------------------------------------------------------------------
# Generator
# --------------------------------------------------------------------------
def _lua_str(s):
    return "'" + str(s).replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ") + "'"


def _rect_block(name, r, indent):
    pad = " " * indent
    return (f"{pad}{name} =\n{pad}{{\n"
            f"{pad}    x = {r['x']};\n{pad}    y = {r['y']};\n"
            f"{pad}    width = {r['width']};\n{pad}    height = {r['height']};\n{pad}}}\n")


def generate(cfg):
    c = cfg["center"]
    ui = cfg.get("ui") or c
    profiles = cfg["profiles"]
    default = next((p for p in profiles if not p["units"]), {"units": [], "exports": {}})
    modules = [p for p in profiles if p["units"]]

    out = []
    out.append(f"-- DCS MonitorSetup generated by DCS Monitor Tool on {datetime.datetime.now():%Y-%m-%d %H:%M}\n")
    out.append("-- Resolution to set in DCS (Options > System): "
               f"{cfg.get('_resolution', '?')}\n\n")
    if cfg.get("displays"):
        out.append("-- Displays table: every monitor DCS uses, relative to the Windows main display.\n")
        out.append("-- With it, x = 0 / y = 0 is the left/top edge of ALL these monitors, so monitors\n")
        out.append("-- left of or above the main display can be used.\n")
        out.append("displays =\n{\n")
        for i, d in enumerate(cfg["displays"], 1):
            out.append(f"    [{i}] = {{ x = {d['x']}, y = {d['y']}, width = {d['width']}, height = {d['height']} }},\n")
        out.append("}\n\n")
    out.append("_ = function(p) return p; end;\n")
    out.append(f"name = _({_lua_str(cfg['name'])});\n")
    out.append(f"Description = {_lua_str(cfg.get('description') or cfg['name'])}\n\n")
    out.append("Viewports =\n{\n    Center =\n    {\n")
    out.append(f"        x = {c['x']};\n        y = {c['y']};\n")
    out.append(f"        width = {c['width']};\n        height = {c['height']};\n")
    aspect = round(c["width"] / c["height"], 6) if c["height"] else 1.0
    out.append("        viewDx = 0;\n        viewDy = 0;\n")
    out.append(f"        aspect = {aspect};\n    }}\n}}\n\n")

    if default["exports"]:
        out.append("--//////////////////////////////////////\n")
        out.append("-- Default exports (every module not listed in reconfigure_for_unit)\n")
        out.append("--//////////////////////////////////////\n\n")
        for n, r in default["exports"].items():
            out.append(_rect_block(n, r, 0))
        out.append("\n")

    if modules:
        all_names = []
        for p in profiles:
            for n in p["exports"]:
                if n not in all_names:
                    all_names.append(n)
        out.append("--//////////////////////////////////////\n")
        out.append("-- Per-module exports\n")
        out.append("--//////////////////////////////////////\n\n")
        out.append("function reconfigure_for_unit(unit_type)\n")
        out.append("    -- clear every export first so nothing leaks from the previous module\n")
        for n in all_names:
            out.append(f"    {n} = nil\n")
        out.append("\n")
        for i, p in enumerate(modules):
            cond = " or ".join(f'unit_type == "{u}"' for u in p["units"])
            out.append(f"    {'if' if i == 0 else 'elseif'} {cond} then\n")
            if not p["exports"]:
                out.append("        -- no exports for this module\n")
            for n, r in p["exports"].items():
                out.append(_rect_block(n, r, 8))
        out.append("    else\n")
        if not default["exports"]:
            out.append("        -- no exports for other modules\n")
        for n, r in default["exports"].items():
            out.append(_rect_block(n, r, 8))
        out.append("    end\nend\n\n")

    for n in UI_NAMES:
        out.append(_rect_block(n, ui, 0))
    return "".join(out)
