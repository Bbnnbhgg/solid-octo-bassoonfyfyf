--[[ BuiltinSounds: AnimForge's default SoundProvider. It plays the sound files that ship with every Roblox install
  (rbxasset://sounds/...), so a bundle is audible without any uploaded audio and no asset id is ever guessed.

  Logical names -> files (measured from the files themselves):
    footstep  action_footsteps_plastic.mp3  4 steps in one file, played one region at a time (L / R alternate)
    whoosh    action_jump.mp3               a short air burst, pitched down
    impact    impact_explosion_03.mp3       its first 0.6 s, quiet, pitched up and faded: a hit, not an explosion
    thud      action_jump_land.mp3          a landing
  An event whose sound is a content id (rbxasset:// or rbxassetid://) plays that id as it is.
  Sounds are pooled per part (made at Preload or first use, reused after), 3D on the event's part or 2D in SoundService.
  These stand-ins are the floor, not the goal: connect a real SFX library through SoundProvider (docs/SOUNDS.md).
]]
local SoundService = game:GetService("SoundService")

local Parts = require(script.Parent.Parts)
local SoundProvider = require(script.Parent.SoundProvider)

local BuiltinSounds = {}

BuiltinSounds.Library = {
	footstep = {
		id = "rbxasset://sounds/action_footsteps_plastic.mp3", volume = 0.9, min = 5, max = 60,
		regions = { { 0.03, 0.55 }, { 0.62, 1.15 }, { 1.2, 1.75 }, { 1.8, 2.4 } },
	},
	whoosh = { id = "rbxasset://sounds/action_jump.mp3", volume = 0.8, pitch = 0.85, min = 6, max = 70 },
	impact = { id = "rbxasset://sounds/impact_explosion_03.mp3", volume = 0.35, pitch = 1.25, min = 8, max = 100, region = { 0.03, 0.6 }, fade = 0.3 },
	thud = { id = "rbxasset://sounds/action_jump_land.mp3", volume = 1, min = 6, max = 80 },
}

local POOL = 3 -- sounds per part and name: a fast clip may fire the same event again before the last one ends
local rng = Random.new()
local pools = setmetatable({}, { __mode = "k" }) -- [part or SoundService] = { [key] = { sounds, next } }
local steps = setmetatable({}, { __mode = "k" }) -- [character] = footstep region counter
local fades = setmetatable({}, { __mode = "k" }) -- [Sound] = play counter (a fade only touches the play it belongs to)
local warned = {}

local function definition(name)
	if type(name) ~= "string" then
		return nil
	end
	if name:match("^rbxasset") then
		return { id = name, volume = 1 }
	end
	local def = BuiltinSounds.Library[name]
	if not def and not warned[name] then
		warned[name] = true
		warn("[AnimForge] BuiltinSounds has no sound called '" .. name .. "' (it knows footstep, whoosh, impact, thud)")
	end
	return def
end

local function holder(event, part)
	if event.spatial == "2D" or not part then
		return SoundService
	end
	return part
end

local function pool(event, def, part)
	local where = holder(event, part)
	local byKey = pools[where]
	if not byKey then
		byKey = {}
		pools[where] = byKey
	end
	local key = def.id
	local entry = byKey[key]
	if entry then
		for i = #entry.sounds, 1, -1 do
			if not entry.sounds[i].Parent then
				table.remove(entry.sounds, i)
			end
		end
	end
	if not entry or #entry.sounds == 0 then
		entry = { sounds = {}, next = 0 }
		for i = 1, POOL do
			local sound = Instance.new("Sound")
			sound.Name = "AnimForge_" .. (event.sound or "sound") .. "_" .. i
			sound.SoundId = def.id
			sound.RollOffMode = Enum.RollOffMode.InverseTapered
			sound.RollOffMinDistance = def.min or 6
			sound.RollOffMaxDistance = def.max or 80
			sound.Parent = where
			table.insert(entry.sounds, sound)
		end
		byKey[key] = entry
	end
	return entry
end

function BuiltinSounds.Preload(events, character)
	for _, event in events do
		local def = definition(event.sound)
		if def then
			pool(event, def, Parts.find(character, event.part))
		end
	end
end

function BuiltinSounds.Play(event, character, part)
	local def = definition(event.sound)
	if not def then
		return
	end
	local entry = pool(event, def, part)
	entry.next = entry.next % #entry.sounds + 1
	local sound = entry.sounds[entry.next]
	local region = def.region
	if def.regions then
		local n = ((steps[character] or 0) % #def.regions) + 1
		steps[character] = n
		region = def.regions[n]
	end
	sound:Stop()
	local token = (fades[sound] or 0) + 1 -- a newer play of this Sound cancels the fade of the one before
	fades[sound] = token
	sound.PlaybackSpeed = SoundProvider.vary((event.pitch or 1) * (def.pitch or 1), event.pitch_random, rng)
	local volume = SoundProvider.vary((event.volume or 0.5) * (def.volume or 1), event.volume_random, rng)
	sound.Volume = math.clamp(volume, 0, 3)
	if region then
		sound.PlaybackRegionsEnabled = true
		sound.PlaybackRegion = NumberRange.new(region[1], region[2])
		sound.TimePosition = region[1]
	else
		sound.PlaybackRegionsEnabled = false
		sound.TimePosition = 0
	end
	sound:Play()
	if def.fade and region then
		local length = (region[2] - region[1]) / math.max(sound.PlaybackSpeed, 0.05)
		local hold = math.max(length - def.fade, 0)
		local start = sound.Volume
		task.delay(hold, function()
			local count = 8
			for i = 1, count do
				if fades[sound] ~= token or not sound.IsPlaying then
					return
				end
				sound.Volume = start * (1 - i / count)
				task.wait(def.fade / count)
			end
		end)
	end
end

function BuiltinSounds.Stop(character)
	steps[character] = nil
end

return BuiltinSounds
