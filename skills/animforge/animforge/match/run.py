"""What `af match` does: the video's frames, the camera of every key frame, the poses from the marks, and the sheet the owner judges.

    frames(m)      the clip's stretch of the video, full size -> Cache\\match\\<clip>\\f_00005.png (video frame numbers)
    cameras(m)     every key frame's angle: from the map's straight lines, carried from frame to frame by the scenery (cam.py)
    solve(m)       the marks -> body, head, limbs, landmarks, all frames at once (solve.py, scene.py), and the prop; a limb no mark shows is a
                   guess between its neighbours, and said so. Frames already solved stay and help their neighbours
    sheet(m)       Renders\\match\\<clip>\\match_sheet.jpg: video | boxes over the video | our figure, for every key frame
    faces(m)       every box's faces straightened out of the video, frame by frame: a print on the wrong face shows a mis-named corner
    face(m)        after a solve: the root's front, set so that the body looks ahead on the first key (unless it was given)
    pose_keys(m)   the matched poses as key-pose fields (keypose\\kit.py), in the root's own axes
Heavy parts run side by side, one process a frame. The code: video.py (frames, cameras), poses.py (solve, report), show.py (sheet, crops, faces),
keys.py (pose_keys)."""
from .keys import face, fields, pose_keys  # noqa: F401
from .poses import FAR_OFF, FLOOR, HELD, LOOSE, SLIDE, _low, report, solve  # noqa: F401
from .show import crops, faces, sheet, view  # noqa: F401
from .video import WORKERS, _each, begin, cameras, frames, key_frames, more, picture  # noqa: F401
