-- Plays animations on dummies. One clock for everything: speed, pause, single frames and scrubbing work on all of it at once.
local RunService = game:GetService("RunService")

local Library = require(script.Parent.Library)
local Util = require(script.Parent.Util)

-- a track that reaches its full length stops and drops its pose, so the last frame is held this far before the end (seconds)
local EDGE = 1e-3

local Playback = {
	Speed = 1,
	Paused = false,
	Loop = nil :: boolean?, -- nil: as each animation says, true / false: the Loop button
	Main = nil :: any, -- the playback the scrub bar shows
	Changed = Util.signal(), -- speed, pause, loop or Main changed
	Marker = Util.signal(), -- (dummy, name, value, time, anim)
}

local active: { any } = {}
local busy: { [AnimationTrack]: boolean } = {}
local clock = 0
local timers: { any } = {}

------------------------------------------------------------------------------------------------ tracks
local function acquire(dummy, anim): AnimationTrack?
	local sequence = anim[dummy.Rig]
	if not sequence then
		return nil
	end
	local pool = dummy.Pool[sequence]
	if not pool then
		pool = {}
		dummy.Pool[sequence] = pool
	end
	for _, t in pool do
		if not busy[t] and not t.IsPlaying and t.WeightCurrent < 0.01 then
			return t
		end
	end
	local t = dummy.Animator:LoadAnimation(Library.animation(sequence))
	table.insert(pool, t)
	return t
end

local function rate(p, item): number
	return (Playback.Paused or item.Done) and 0 or Playback.Speed * p.Rate
end

local function refresh(p)
	for _, item in p.Items do
		item.Track:AdjustSpeed(rate(p, item))
	end
end

local function loopMode(p)
	local loop = p.Fixed
	if loop == nil then
		loop = Playback.Loop
	end
	if loop == nil then
		loop = p.Anim.Loop
	end
	p.Looping = loop
	p.Cyclic = loop and p.Anim.Loop -- a real cycle runs round on its own; a one-shot is started again
	for _, item in p.Items do
		item.Track.Looped = p.Cyclic
	end
end

local function fire(p, item, name: string, value: string, time: number)
	p.Marked:Fire(item.Dummy, name, value, time)
	Playback.Marker:Fire(item.Dummy, name, value, time, p.Anim)
end

-- where each track of a playback stands, in its own time (a cycle runs round at its own length)
local function times(p): { number }
	local out = {}
	for i, item in p.Items do
		out[i] = p.Cyclic and item.Track.TimePosition or math.min(p.Time, item.Length)
	end
	return out
end

-- fires the markers that a step forward went over (a cycle may have wrapped round)
local function crossed(p, from: { number }, to: { number })
	for i, item in p.Items do
		local a, b = from[i], to[i]
		for _, m in item.Info.Markers do
			local t = m.Time
			if (b >= a and t > a + 1e-4 and t <= b + 1e-4) or (b < a and (t > a + 1e-4 or t <= b + 1e-4)) then
				fire(p, item, m.Name, m.Value, t)
			end
		end
	end
end

local function runDue()
	if #timers == 0 then
		return
	end
	local due = {}
	for i = #timers, 1, -1 do
		if timers[i].Time <= clock then
			table.insert(due, table.remove(timers, i))
		end
	end
	table.sort(due, function(a, b)
		return a.Time < b.Time
	end)
	for _, t in due do
		task.spawn(t.Run, clock - t.Time)
	end
end

local function listen(p, item)
	local seen = {}
	for _, m in item.Info.Markers do
		if not seen[m.Name] then
			seen[m.Name] = true
			table.insert(item.Links, item.Track:GetMarkerReachedSignal(m.Name):Connect(function(value)
				if not p.Alive or Playback.Paused then
					return
				end
				-- the marker's own time, not the moment the engine noticed it
				local at, best = item.Track.TimePosition, nil
				for _, o in item.Info.Markers do
					if o.Name == m.Name and (o.Value == value or value == nil) then
						local d = math.abs(o.Time - at)
						d = p.Cyclic and math.min(d, item.Length - d) or d
						if not best or d < best[1] then
							best = { d, o }
						end
					end
				end
				fire(p, item, m.Name, value or "", best and best[2].Time or at)
			end))
		end
	end
end

local function release(item, fade: number)
	for _, l in item.Links do
		l:Disconnect()
	end
	item.Links = {}
	busy[item.Track] = nil
	item.Track:Stop(fade)
	local dummy = item.Dummy
	dummy.Playing -= 1
	if dummy.Playing == 0 and dummy.OnIdle then
		dummy.OnIdle()
	end
end

local function drop(p)
	p.Alive = false
	local i = table.find(active, p)
	if i then
		table.remove(active, i)
	end
	if Playback.Main == p then
		Playback.Main = active[#active]
		Playback.Changed:Fire()
	end
end

------------------------------------------------------------------------------------------------ starting and stopping
-- loads the tracks, so that a later start is exact. Yields for a moment the first time
function Playback.preload(who, anim)
	for _, d in who do
		local t = acquire(d, anim)
		local t0 = os.clock()
		while t and t.Length == 0 and os.clock() - t0 < 3 do
			task.wait()
		end
	end
end

-- opts: Loop, Speed, StartAt, Fade, Layer, Hold, Priority (see API.md)
function Playback.start(who, anim, opts)
	opts = opts or {}
	Playback.preload(who, anim)
	local fade = opts.Fade or 0
	if not opts.Layer then
		for _, d in who do
			Playback.stopOn(d, fade)
		end
	end
	local p = {
		Anim = anim, Items = {}, Rate = opts.Speed or 1, Fixed = opts.Loop, Hold = opts.Hold ~= false,
		Time = 0, Length = 0, Alive = true, Finished = false, Ended = Util.signal(), Marked = Util.signal(),
	}
	for _, d in who do
		local t = acquire(d, anim)
		if t then
			local info = anim.Info[d.Rig]
			table.insert(p.Items, { Dummy = d, Track = t, Info = info, Length = info.Length, Done = false, Links = {} })
			p.Length = math.max(p.Length, info.Length)
			busy[t] = true
			d.Playing += 1
			if d.OnBusy then
				d.OnBusy()
			end
		end
	end
	if #p.Items == 0 then
		return nil
	end
	loopMode(p)
	local from = opts.StartAt or 0
	for _, item in p.Items do
		listen(p, item)
		if opts.Priority then
			item.Track.Priority = opts.Priority
		end
		item.Track:Play(fade, 1, rate(p, item))
	end
	table.insert(active, p)
	if from > 0 then
		Playback.seek(p, from)
		for _, item in p.Items do -- markers that the late start jumped over
			for _, m in item.Info.Markers do
				if m.Time <= from and from < 0.2 then
					fire(p, item, m.Name, m.Value, m.Time)
				end
			end
		end
	end
	if opts.Main ~= false then
		Playback.Main = p
		Playback.Changed:Fire()
	end
	return p
end

function Playback.stop(p, fade: number?)
	if not p.Alive then
		return
	end
	for _, item in p.Items do
		release(item, fade or 0)
	end
	p.Items = {}
	drop(p)
end

-- everything that plays on one dummy
function Playback.stopOn(dummy, fade: number?)
	for _, p in table.clone(active) do
		for i = #p.Items, 1, -1 do
			if p.Items[i].Dummy == dummy then
				release(p.Items[i], fade or 0)
				table.remove(p.Items, i)
			end
		end
		if #p.Items == 0 then
			drop(p)
		end
	end
end

function Playback.stopAll(fade: number?)
	for _, p in table.clone(active) do
		Playback.stop(p, fade)
	end
end

function Playback.active()
	return active
end

------------------------------------------------------------------------------------------------ time
function Playback.seek(p, time: number)
	p.Time = p.Cyclic and time % p.Length or math.clamp(time, 0, p.Length)
	p.Finished = false
	for _, item in p.Items do
		local last = item.Length - EDGE
		if p.Cyclic then
			item.Track.TimePosition = math.min(time % item.Length, last)
		else
			item.Done = p.Time >= last
			item.Track.TimePosition = math.min(p.Time, last)
		end
	end
	refresh(p)
end

-- time, frame and number of frames, as the scrub bar shows them
function Playback.where(p): (number, number, number)
	local info = p.Items[1] and p.Items[1].Info or p.Anim
	local t = math.min(p.Time, p.Length)
	return t, math.floor(t * info.FPS + 0.5 + 1e-4), math.round(p.Length * info.FPS)
end

-- one frame back or forward (n = -1 / 1), paused. Everything that plays moves along with the scrub bar's animation and the clock, and a step
-- forward fires the markers it goes over, so a Hit shows on its own frame
function Playback.step(n: number)
	local main = Playback.Main
	Playback.setPaused(true)
	if not (main and main.Items[1]) then
		return
	end
	local fps = main.Items[1].Info.FPS
	local _, frame, frames = Playback.where(main)
	local d = n / fps
	clock += d
	for _, p in table.clone(active) do
		local from = times(p)
		if p == main then
			local f = frame + n
			if p.Cyclic then
				f %= frames
			end
			Playback.seek(p, f / fps)
		else
			Playback.seek(p, p.Time + d)
		end
		if n > 0 then
			crossed(p, from, times(p))
		end
	end
	if n > 0 then
		runDue()
	end
end

function Playback.setPaused(on: boolean)
	if Playback.Paused ~= on then
		Playback.Paused = on
		for _, p in active do
			refresh(p)
		end
		Playback.Changed:Fire()
	end
end

function Playback.setSpeed(speed: number)
	Playback.Speed = speed
	for _, p in active do
		refresh(p)
	end
	Playback.Changed:Fire()
end

function Playback.setLoop(on: boolean?)
	Playback.Loop = on
	for _, p in active do
		local t = p.Time
		loopMode(p)
		if p.Looping and p.Finished then
			t = 0
		end
		Playback.seek(p, t)
	end
	Playback.Changed:Fire()
end

-- seconds that run at the panel's speed and stand still while paused
function Playback.clock(): number
	return clock
end

-- runs fn(late) at that clock time; late = how far the clock has run past it
function Playback.at(time: number, fn: (number) -> ()): () -> ()
	local entry = { Time = time, Run = fn }
	table.insert(timers, entry)
	return function()
		local i = table.find(timers, entry)
		if i then
			table.remove(timers, i)
		end
	end
end

local function finish(p)
	if p.Looping then
		p.Time = 0
		for _, item in p.Items do
			item.Done = false
			item.Track:Play(0, 1, rate(p, item))
		end
	elseif not p.Finished then
		p.Finished = true
		p.Ended:Fire()
		if not p.Hold then
			Playback.stop(p, 0.1)
		end
	end
end

-- before the engine moves the tracks: p.Time is where they will be after this frame
RunService.PreAnimation:Connect(function(dt)
	if Playback.Paused then
		return
	end
	local d = dt * Playback.Speed
	clock += d
	runDue()
	for _, p in table.clone(active) do
		if p.Cyclic then
			local item = p.Items[1]
			p.Time = item and (item.Track.TimePosition + d * p.Rate) % item.Length or 0
		elseif not p.Finished then
			p.Time = p.Time + d * p.Rate
			for _, item in p.Items do
				if not item.Done and p.Time >= item.Length - EDGE then
					item.Done = true
					item.Track:AdjustSpeed(0)
					item.Track.TimePosition = item.Length - EDGE
					for _, m in item.Info.Markers do -- the engine never gets to a marker on the very last frame
						if m.Time >= item.Length - EDGE then
							fire(p, item, m.Name, m.Value, m.Time)
						end
					end
				end
			end
			if p.Time >= p.Length then
				p.Time = p.Length
				finish(p)
			end
		end
	end
end)

------------------------------------------------------------------------------------------------ timed list
-- list of {At = seconds from the start | marker name, From = entry the marker belongs to, Delay =, Who =, Anim =, ...options of start}
function Playback.sequence(list, opts)
	opts = opts or {}
	local run = { Alive = true, Plays = {}, Cancel = {}, Ended = Util.signal() }
	for _, e in list do
		Playback.preload(e.Who, e.Anim)
	end
	-- when each entry starts, to know how long one round takes
	local start, total = {}, 0
	for i, e in list do
		if type(e.At) == "string" then
			local from = e.From or i - 1
			local t = 0
			for _, m in list[from].Anim.Markers do
				if m.Name == e.At then
					t = m.Time
					break
				end
			end
			start[i] = start[from] + t / (list[from].Speed or 1) + (e.Delay or 0)
		else
			start[i] = (e.At or 0) + (e.Delay or 0)
		end
		total = math.max(total, start[i] + e.Anim.Length / (e.Speed or 1))
	end
	total = opts.Length or total

	local function round(base: number)
		local started = {}
		local function begin(i: number, late: number)
			if not run.Alive or started[i] then
				return
			end
			started[i] = true
			local e = list[i]
			local o = table.clone(e)
			o.StartAt = (e.StartAt or 0) + late * (e.Speed or 1)
			local p = Playback.start(e.Who, e.Anim, o)
			if p then
				table.insert(run.Plays, p)
				p.Marked:Connect(function(_, name)
					for j, other in list do
						if type(other.At) == "string" and (other.From or j - 1) == i and other.At == name and not started[j] then
							if (other.Delay or 0) > 0 then
								table.insert(run.Cancel, Playback.at(clock + other.Delay, function(l)
									begin(j, l)
								end))
							else
								begin(j, 0)
							end
						end
					end
				end)
			end
		end
		for i, e in list do
			if type(e.At) ~= "string" then
				table.insert(run.Cancel, Playback.at(base + start[i], function(late)
					begin(i, late)
				end))
			end
		end
		table.insert(run.Cancel, Playback.at(base + total, function()
			if opts.Loop then
				run.Cancel = {}
				round(base + total)
			else
				run.Ended:Fire()
			end
		end))
	end
	round(clock)

	function run.Stop(fade: number?)
		if run.Alive then
			run.Alive = false
			for _, c in run.Cancel do
				c()
			end
			for _, p in run.Plays do
				Playback.stop(p, fade)
			end
		end
	end
	function run.OnEnd(fn)
		return run.Ended:Connect(fn)
	end
	return run
end

return Playback
