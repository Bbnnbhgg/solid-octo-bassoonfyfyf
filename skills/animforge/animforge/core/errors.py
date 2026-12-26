"""Errors that teach: a short code, the clip, the frames, the likely cause and the exact command to fix or inspect it.

Every command catches AFError and prints it (or returns it under --json). Codes are listed in docs/ERRORS.md.
"""


class AFError(Exception):
    def __init__(self, code, message, clip=None, frames=None, cause=None, fix=None, data=None):
        super().__init__(message)
        self.code, self.message, self.clip, self.frames, self.cause, self.fix, self.data = code, message, clip, frames, cause, fix, data

    def to_dict(self):
        d = {"ok": False, "error": self.code, "message": self.message}
        for k in ("clip", "frames", "cause", "fix", "data"):
            v = getattr(self, k)
            if v is not None:
                d[k] = v
        return d

    def text(self):
        lines = ["ERROR %s: %s" % (self.code, self.message)]
        if self.clip:
            lines.append("  clip:         %s" % self.clip)
        if self.frames:
            lines.append("  frames:       %s" % self.frames)
        if self.cause:
            lines.append("  likely cause: %s" % self.cause)
        if self.fix:
            lines.append("  next:         %s" % self.fix)
        return "\n".join(lines)


# the codes in one place (also printed by `af errors`)
CODES = {
    "E_NO_CLIP": "no clip with that id in the Library",
    "E_NO_VERSION": "the clip has no such version",
    "E_KEEP_LOCKED": "the clip is graded KEEP: it is never changed (the owner can override the grade)",
    "E_MOVE_CHANGE": "a fix would change the move to pass a gate: the move wins (use the counter-moves; the owner can allow it)",
    "E_NO_SOURCE": "an input file is missing",
    "E_BAD_INPUT": "an argument or input file is not valid",
    "E_GATE_FAIL": "one or more automatic gates failed",
    "E_RENDER": "a render failed",
    "E_BLENDER": "a headless Blender step failed",
    "E_ROJO": "Rojo could not write the .rbxm",
    "E_ENGINE_MISSING": "a pose engine is not installed (none is needed)",
    "E_ENGINE_FAILED": "a pose engine ran and failed",
    "E_LICENSE": "a model needs a licence the owner has to accept personally",
    "E_STUDIO": "Roblox Studio is needed for this step and is not available",
    "E_JOB": "a job stage failed",
    "E_BEATS_PENDING": "posing waits for the owner's beats ok",
    "E_MATCH_PENDING": "posing waits for the owner's match ok",
    "E_PUBLISH_BLOCKED": "AnimForge never publishes anything",
    "E_FORBIDDEN": "only the owner does this (their Gold approval, beats ok, match ok, --allow-move-change, KEEP overrides): agents never do",
    "E_NOT_FOUND": "the web UI has no such file or job",
    "E_NOT_BUILT": "that af command is not built yet",
    "E_BUG": "a bug in AnimForge: the trace is in Logs\\cli.jsonl",
    "E_CANCELLED": "the call was cancelled before af finished",
    "E_TIMEOUT": "af did not finish in time and was stopped",
    "E_HTTP": "the web server answered an HTTP error",
}
