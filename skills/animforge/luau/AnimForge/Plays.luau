--[[ Plays: the machinery behind AnimForge.Play (init.luau has the public API). One play = one handle: a bundle on one
  character, driven by its AnimationTrack (markers from GetMarkerReachedSignal) or, where this machine has no track, by the
  clock (Timeline.luau). Ends exactly once (finish) with a reason; the character leaving the game ends all its plays.
]]
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Bundles = require(script.Parent.Bundles)
local BuiltinSounds = require(script.Parent.BuiltinSounds)
local Net = require(script.Parent.Net)
local Parts = require(script.Parent.Parts)
local Recipes = require(script.Parent.Recipes)
local Signal = require(script.Parent.Signal)
local SoundProvider = require(script.Parent.SoundProvider)
local Timeline = require(script.Parent.Timeline)
local VFXProvider = require(script.Parent.VFXProvider)

local IS_CLIENT = RunService:IsClient()
local IS_SERVER = RunService:IsServer()

local Plays = {
	IS_CLIENT = IS_CLIENT, IS_SERVER = IS_SERVER,
	enabled = { Sounds = true, VFX = true, Hits = true }, -- Hits: a bundle's hit effects play at its Hit marker by themselves
	sounds = BuiltinSounds, -- the SoundProvider in use
	vfx = VFXProvider.Builtin, -- the VFX provider in use
	remote = nil, -- the RemoteEvent, once Start has found or made it
	Fired = Signal.new(),
	Played = Signal.new(),
}

local tracks = setmetatable({}, { __mode = "k" }) -- [Animator] = { [Animation] = AnimationTrack }
local current = setmetatable({}, { __mode = "k" }) -- [AnimationTrack] = the play using it now
local plays = setmetatable({}, { __mode = "k" }) -- [character] = { [bundle name] = play }
local watchers = setmetatable({}, { __mode = "k" }) -- [character] = AncestryChanged connection
local preloaded = setmetatable({}, { __mode = "k" }) -- [character] = { [bundle name] = true }
local following = {} -- [key] = a play another client or the server announced
Plays.plays, Plays.preloaded, Plays.current = plays, preloaded, current

local Handle = {}
Handle.__index = Handle

local function speedOf(x)
	x = tonumber(x) or 1
	if x ~= x then
		return 1
	end
	return math.clamp(x, 0, Net.MAX_SPEED)
end

local WARM = 0.1 -- seconds a move runs before its first effect (animforge/bundle/swing.py has the same number for everything that is no loop)

local function distanceTo(character)
	local me = Players.LocalPlayer and Players.LocalPlayer.Character
	local from = me and me:FindFirstChild("HumanoidRootPart")
	local to = character:FindFirstChild("HumanoidRootPart") or character.PrimaryPart
	if not to then
		return nil
	end
	if from then
		return (from.Position - to.Position).Magnitude
	end
	local camera = workspace.CurrentCamera
	return camera and (camera.CFrame.Position - to.Position).Magnitude
end

-- hold the animation nearly still for a moment (the frame of a hit), then go on at the play's own speed
local function hitstop(play, seconds, speed)
	local track = play.Track
	if play.done or play.Loop or not track or current[track] ~= play then
		return
	end
	play.held = (play.held or 0) + 1
	local held = play.held
	track:AdjustSpeed(play.Speed * math.clamp(speed or 0.05, 0.01, 1))
	task.delay(math.clamp(seconds or 0.06, 0, 0.5), function()
		if not play.done and play.held == held and current[track] == play then
			track:AdjustSpeed(play.Speed)
		end
	end)
end

local function context(play, part)
	local distance = 0
	if not play.Own then
		distance = distanceTo(play.Character)
	end
	return {
		Character = play.Character, Rig = play.Rig, Bundle = play.Name, Part = part, Own = play.Own == true,
		Distance = distance, Key = play.Key, Speed = play.Speed, Time = play.Track and play.Track.TimePosition or (os.clock() - play.started) * play.Speed,
		Hitstop = function(seconds, speed)
			hitstop(play, seconds, speed)
		end,
	}
end

------------------------------------------------------------------------------------------------ ending
local function finish(play, reason)
	if play.done then
		return
	end
	play.done = true
	if play.Track and current[play.Track] == play then
		current[play.Track] = nil
	end
	if reason ~= "finished" and Plays.remote then -- followers end a finished play by themselves; anything else they are told
		if IS_SERVER and play.announced then
			Plays.remote:FireAllClients("stop", play.Key)
		elseif play.remote then
			Plays.remote:FireServer("stop", play.Key)
		end
	end
	if play.timeline then
		play.timeline:stop()
	end
	for _, span in play.spans do
		pcall(span.stop)
	end
	table.clear(play.spans)
	if play.Key and following[play.Key] == play then
		following[play.Key] = nil
	end
	local character = play.Character
	local byName = plays[character]
	if byName and byName[play.Name] == play then
		byName[play.Name] = nil
		if next(byName) == nil then
			plays[character] = nil
			if watchers[character] then
				watchers[character]:Disconnect()
				watchers[character] = nil
			end
			if IS_CLIENT then
				SoundProvider.call(Plays.sounds, "Stop", character)
				VFXProvider.call(Plays.vfx, "Stop", context(play, nil))
			end
		end
	end
	play.Ended:Fire(reason)
end

local function watch(character)
	if watchers[character] then
		return
	end
	watchers[character] = character.AncestryChanged:Connect(function()
		if not character:IsDescendantOf(game) then
			for _, play in table.clone(plays[character] or {}) do
				finish(play, "removed")
			end
		end
	end)
end

local function register(play)
	local character = play.Character
	local old = plays[character] and plays[character][play.Name]
	if old and old ~= play then
		finish(old, "replaced")
	end
	local byName = plays[character]
	if not byName then
		byName = {}
		plays[character] = byName
	end
	byName[play.Name] = play
	watch(character)
end

------------------------------------------------------------------------------------------------ events
local function onMarker(play, name, value)
	if play.done then
		return
	end
	play.Marker:Fire(name, value)
	if not IS_CLIENT then
		return
	end
	for id, span in play.spans do -- spans (a trail from Swing) that end on this marker
		if span.ends == name then
			play.spans[id] = nil
			pcall(span.stop)
		end
	end
	local bundle, character = play.Bundle, play.Character
	if Plays.enabled.Sounds and play.opts.Sounds ~= false then
		for _, e in bundle.SoundByMarker[name] or {} do
			SoundProvider.call(Plays.sounds, "Play", e, character, Parts.find(character, e.part, play.Rig))
			Plays.Fired:Fire({ Character = character, Bundle = play.Name, Marker = name, Kind = "sound", Event = e })
		end
	end
	if Plays.enabled.VFX and play.opts.VFX ~= false then
		for _, e in Bundles.look(bundle.Rigs[play.Rig], play.Theme).VFXByMarker[name] or {} do
			if e.hit and not Plays.enabled.Hits then
				continue -- the game says itself when a hit lands: AnimForge.Impact
			end
			if play.Loop and (os.clock() - play.started) * play.Speed < WARM then -- a loop that has just begun: nothing at once, what stays on comes a little later
				if e.kind ~= "aura" or e["until"] ~= nil then
					continue
				end
				e = table.clone(e)
				e.delay = WARM
			end
			local stop = VFXProvider.call(Plays.vfx, "Play", e, context(play, Parts.find(character, e.part, play.Rig)))
			if type(stop) == "function" then
				local old = play.spans[e.id]
				if old then
					pcall(old.stop)
				end
				play.spans[e.id] = { ends = e["until"], stop = stop }
			end
			Plays.Fired:Fire({ Character = character, Bundle = play.Name, Marker = name, Kind = "vfx", Event = e })
		end
	end
end

-- markers at the very start may come before the track reports them: fired here, and the track's own first one is skipped
local function fireZero(play, info)
	for _, m in info.Markers do
		if m.time <= 1 / 120 then
			play.zero[m.name] = true
			task.defer(onMarker, play, m.name, m.value or "")
		end
	end
end

local function preload(play)
	if not IS_CLIENT then
		return
	end
	local done = preloaded[play.Character]
	if not done then
		done = {}
		preloaded[play.Character] = done
	end
	local key = play.Name .. "/" .. tostring(play.Theme)
	if done[key] then
		return
	end
	done[key] = true
	if #play.Bundle.Sound > 0 then
		SoundProvider.call(Plays.sounds, "Preload", play.Bundle.Sound, play.Character)
	end
	local vfx = Bundles.look(play.Bundle.Rigs[play.Rig], play.Theme).VFX
	if #vfx > 0 then
		VFXProvider.call(Plays.vfx, "Preload", vfx, context(play, nil))
	end
end

------------------------------------------------------------------------------------------------ tracks
local function trackFor(animator, animation, info)
	local byAnimation = tracks[animator]
	if not byAnimation then
		byAnimation = {}
		tracks[animator] = byAnimation
	end
	local track = byAnimation[animation]
	if track then
		return track
	end
	track = animator:LoadAnimation(animation)
	byAnimation[animation] = track
	for name in info.Names do
		track:GetMarkerReachedSignal(name):Connect(function(value)
			local play = current[track]
			if play and not (play.zero[name] and os.clock() - play.started < 0.1) then
				onMarker(play, name, value)
			end
		end)
	end
	track.Stopped:Connect(function()
		local play = current[track]
		if play and not play.done and not track.IsPlaying then
			if play.Loop then
				finish(play, "interrupted")
			else
				finish(play, "finished")
			end
		end
	end)
	return track
end

local function startTrack(play, info, opts, fade, weight)
	local animation, why = Bundles.animation(play.Bundle, play.Rig)
	if not animation then
		Bundles.warnOnce("animation:" .. play.Name .. play.Rig, why)
		return false
	end
	local animator = Parts.animator(play.Character)
	if not animator then
		Bundles.warnOnce("animator:" .. play.Character:GetFullName(), play.Character:GetFullName() .. " has no Animator (Humanoid or AnimationController)")
		return false
	end
	local track = trackFor(animator, animation, info)
	local other = current[track]
	if other and other ~= play then
		finish(other, "replaced")
	end
	if track.IsPlaying then
		track:Stop(0)
	end
	track.Looped = play.Loop
	if typeof(opts.Priority) == "EnumItem" then
		track.Priority = opts.Priority
	elseif type(opts.Priority) == "string" then
		pcall(function()
			track.Priority = Enum.AnimationPriority[opts.Priority]
		end)
	end
	current[track] = play
	play.Track = track
	track:Play(fade, weight, play.Speed)
	return true
end

local function theme(name)
	if type(name) == "string" and Recipes.Themes[name] then
		return name
	end
	return nil
end

local function newPlay(character, name, bundle, rig, opts)
	return setmetatable({
		Name = name, Character = character, Rig = rig, Bundle = bundle, Speed = 1, Loop = false, Own = false,
		Ended = Signal.new(), Marker = Signal.new(),
		opts = opts or {}, spans = {}, zero = {}, done = false, started = os.clock(), Theme = theme(opts and opts.Theme),
	}, Handle)
end

local function clock(play, info, start, late)
	play.timeline = Timeline.new({
		markers = info.Markers, length = info.Length, loop = play.Loop, speed = play.Speed, start = start, late = late,
	}, function(name, value)
		onMarker(play, name, value)
	end, function(reason)
		finish(play, reason)
	end)
end

------------------------------------------------------------------------------------------------ handle
function Handle:Stop(fade)
	if self.done then
		return
	end
	if self.Track and current[self.Track] == self then
		self.Track:Stop(tonumber(fade) or 0.1)
	end
	finish(self, "stopped") -- (finish tells the server or the followers)
end
Handle.Destroy = Handle.Stop

-- a number (speed) or { Speed = , Weight = , Fade = }
function Handle:Adjust(what)
	if self.done then
		return
	end
	local speed, weight, fade = what, nil, nil
	if type(what) == "table" then
		speed, weight, fade = what.Speed, what.Weight, what.Fade
	end
	if speed ~= nil then
		self.Speed = speedOf(speed)
		if self.Track then
			self.Track:AdjustSpeed(self.Speed)
		end
		if self.timeline then
			self.timeline:adjust(self.Speed)
		end
		local position = self:GetTimePosition()
		if IS_SERVER then
			if Plays.remote and self.announced then
				Plays.remote:FireAllClients("adjust", self.Key, self.Speed, workspace:GetServerTimeNow(), position)
			end
		elseif self.remote and Plays.remote then
			Plays.remote:FireServer("adjust", self.Key, self.Speed, position)
		end
	end
	if weight ~= nil and self.Track then
		self.Track:AdjustWeight(tonumber(weight) or 1, tonumber(fade) or 0.1)
	end
end

function Handle:GetTimePosition()
	if self.Track then
		return self.Track.TimePosition
	end
	if self.timeline then
		return self.timeline:timePosition()
	end
	return 0
end

function Handle:IsPlaying()
	return not self.done
end

------------------------------------------------------------------------------------------------ following
local function follow(key, character, name, start, speed, loop, look)
	if typeof(character) ~= "Instance" or not character:IsA("Model") or not character:IsDescendantOf(workspace) then
		return
	end
	local bundle = Bundles.get(name)
	local rig = Parts.rig(character)
	local info = bundle and bundle.Rigs[rig]
	if not info then
		return
	end
	if following[key] then
		finish(following[key], "replaced")
	end
	local play = newPlay(character, name, bundle, rig, { Theme = look })
	play.Key, play.Speed, play.followed = key, speedOf(speed), true
	play.Loop = loop
	if play.Loop == nil then
		play.Loop = info.Loop
	end
	play.Own = Players.LocalPlayer ~= nil and character == Players.LocalPlayer.Character
	preload(play)
	register(play)
	following[key] = play
	if Bundles.uploadedId(bundle, rig) == nil and RunService:IsStudio() then
		-- Studio without an uploaded id: a temporary id does not replicate, so this client plays the animation itself
		if startTrack(play, info, {}, 0.1, 1) then
			local late = (workspace:GetServerTimeNow() - (tonumber(start) or 0)) * play.Speed
			if late > 0.05 and late < info.Length then
				play.Track.TimePosition = late
			end
			fireZero(play, info)
			Plays.Played:Fire(play)
			return
		end
	end
	clock(play, info, tonumber(start), 0.25)
	Plays.Played:Fire(play)
end

local function followAdjust(key, speed, at, position)
	local play = following[key]
	if not play or play.done or type(speed) ~= "number" then
		return
	end
	play.Speed = speedOf(speed)
	if play.timeline then
		play.timeline:adjust(play.Speed, tonumber(at), tonumber(position))
	end
	if play.Track then
		play.Track:AdjustSpeed(play.Speed)
	end
end

local function followStop(key)
	local play = following[key]
	if play then
		if play.Track and current[play.Track] == play then
			play.Track:Stop(0.1)
		end
		finish(play, "stopped")
	end
end

-- the effects of a hit that landed (events with hit = true), at `position` (nil: where the bundle says). Returns how many
local function impact(character, name, position)
	local bundle = Bundles.get(name)
	if not IS_CLIENT or not bundle or typeof(character) ~= "Instance" or not character:IsDescendantOf(workspace) then
		return 0
	end
	local rig = Parts.rig(character)
	local info = bundle.Rigs[rig]
	if not info or not Plays.enabled.VFX then
		return 0
	end
	local play = plays[character] and plays[character][name]
	if not play then
		play = newPlay(character, name, bundle, rig, {})
		play.Own = Players.LocalPlayer ~= nil and character == Players.LocalPlayer.Character
	end
	local n = 0
	for _, e in Bundles.look(info, play.Theme).VFX do
		if e.hit then
			local ctx = context(play, Parts.find(character, e.part, rig))
			ctx.At = typeof(position) == "Vector3" and position or nil
			VFXProvider.call(Plays.vfx, "Play", e, ctx)
			n += 1
		end
	end
	return n
end

Plays.Handle = Handle
Plays.impact = impact
Plays.speedOf, Plays.finish, Plays.register, Plays.preload, Plays.fireZero = speedOf, finish, register, preload, fireZero
Plays.trackFor, Plays.startTrack, Plays.newPlay, Plays.clock = trackFor, startTrack, newPlay, clock
Plays.handlers = { follow = follow, adjust = followAdjust, stop = followStop, impact = impact }

return Plays
