--[[ AnimForge runtime: plays AnimBundles (made by `af bundle <clip>`) with their markers, sounds and VFX.

	local AnimForge = require(ReplicatedStorage.AnimForge.Runtime)
	local handle = AnimForge.Play(character, "SwordSlash", { Speed = 1.2 })
	handle.Marker:Connect(function(name, value) end)   -- every marker, on the server too (hit detection on "Hit")
	handle.Ended:Connect(function(reason) end)         -- "finished" | "stopped" | "replaced" | "removed" | "interrupted"
	handle:Adjust(0.5)       handle:Adjust({ Speed = 1, Weight = 0.5, Fade = 0.2 })       handle:Stop(0.1)

  Picks the R6 or R15 KeyframeSequence from Humanoid.RigType, plays it through the character's Animator (one cached track per
  Animator and bundle), fires the bundle's events on its markers (GetMarkerReachedSignal) and cleans up on Stop, Destroy and
  when the character leaves the game. Sounds and VFX play on clients only. A client's play on its own character is announced
  through the server to the other clients, a server play to every client (Net.luau); they fire the same events in time with
  the animation, which replicates through the Animator. README.md in this folder has the whole API.
]]
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Bundles = require(script.Bundles)
local Chunks = require(script.Chunks)
local BuiltinSounds = require(script.BuiltinSounds)
local Effects = require(script.Effects)
local Equip = require(script.Equip)
local Net = require(script.Net)
local Parts = require(script.Parts)
local Plays = require(script.Plays)
local Recipes = require(script.Recipes)
local SoundProvider = require(script.SoundProvider)
local VFXProvider = require(script.VFXProvider)

local IS_CLIENT, IS_SERVER = Plays.IS_CLIENT, Plays.IS_SERVER
local speedOf, finish, register, preload, fireZero = Plays.speedOf, Plays.finish, Plays.register, Plays.preload, Plays.fireZero
local trackFor, startTrack, newPlay, clock = Plays.trackFor, Plays.startTrack, Plays.newPlay, Plays.clock

local AnimForge = {
	Fired = Plays.Fired, -- every sound / VFX event this client plays: fn({ Character, Bundle, Marker, Kind, Event })
	Played = Plays.Played, -- every play that starts here, own or followed: fn(handle)
	Bundles = Bundles,
	Parts = Parts,
	VFXProvider = VFXProvider,
	Themes = Recipes.Themes,
	Equip = Equip.on, -- (character, toolName) -> Model: a tool from AnimForge.Props into the hand, on Motor6Ds (call it on the server)
	Unequip = Equip.off, -- (character, toolName or nil for all)
}

local started = false
local counter = 0

------------------------------------------------------------------------------------------------ API
function AnimForge.Start()
	if started then
		return
	end
	started = true
	if IS_SERVER then
		Plays.remote = Net.server(Bundles.root(), function(name)
			return Bundles.get(name) ~= nil
		end)
	elseif IS_CLIENT then
		task.spawn(function()
			local root = Bundles.root(true)
			if root then
				Plays.remote = Net.client(root, Plays.handlers)
			end
		end)
	end
end

-- opts: Speed (1), Fade (0.1), Weight (1), Loop (the bundle's), Priority (Enum or name), Sounds (true), VFX (true),
-- Theme (the effects' colours: white, blue, red, fire, gold, green, purple, pink, ice, lightning, dark; the bundle's own without it),
-- Replicate (true: tell the other clients). Returns the handle, or nil (and warns once) when it cannot play
function AnimForge.Play(character, name, opts)
	opts = opts or {}
	AnimForge.Start()
	if typeof(character) ~= "Instance" or not character:IsA("Model") then
		warn("[AnimForge] Play(character, name): character must be a Model, got " .. typeof(character))
		return nil
	end
	local bundle = Bundles.get(name)
	if not bundle then
		Bundles.warnOnce("bundle:" .. tostring(name), "no bundle '" .. tostring(name) .. "' in ReplicatedStorage.AnimForge.Bundles")
		return nil
	end
	local rig = Parts.rig(character)
	local info = bundle.Rigs[rig]
	if not info then
		Bundles.warnOnce("rig:" .. name .. rig, "bundle " .. name .. " has no " .. rig .. " animation")
		return nil
	end
	local play = newPlay(character, name, bundle, rig, opts)
	play.Speed = speedOf(opts.Speed)
	play.Loop = opts.Loop
	if play.Loop == nil then
		play.Loop = info.Loop
	end
	local fade, weight = tonumber(opts.Fade) or 0.1, tonumber(opts.Weight) or 1
	if IS_CLIENT then
		play.Own = true
		preload(play)
		register(play)
		if not startTrack(play, info, opts, fade, weight) then
			finish(play, "failed")
			return nil
		end
		fireZero(play, info)
		local me = Players.LocalPlayer
		if opts.Replicate ~= false and Plays.remote and me and character == me.Character then
			counter += 1
			play.Key, play.remote = counter, true
			Plays.remote:FireServer("play", counter, name, play.Speed, play.Loop, play.Theme)
		end
	else
		counter += 1
		play.Key = "S" .. counter
		register(play)
		if Bundles.uploadedId(bundle, rig) then
			if not startTrack(play, info, opts, fade, weight) then
				finish(play, "failed")
				return nil
			end
			fireZero(play, info)
		elseif RunService:IsStudio() then
			clock(play, info, nil, 0) -- Studio without an uploaded id: the clients play it, the server keeps its time
		else
			finish(play, "failed")
			Bundles.warnOnce("live:" .. name .. rig, "bundle " .. name .. " has no uploaded " .. rig
				.. " id (attribute AnimationId_" .. rig .. "): a live server cannot play it")
			return nil
		end
		if opts.Replicate ~= false and Plays.remote then
			play.announced = true
			Plays.remote:FireAllClients("follow", play.Key, character, name, workspace:GetServerTimeNow(), play.Speed, play.Loop, play.Theme)
		end
	end
	Plays.Played:Fire(play)
	return play
end

-- stop every play on a character (or only the bundle `name`); returns how many
function AnimForge.Stop(character, name, fade)
	local n = 0
	for bundleName, play in table.clone(Plays.plays[character] or {}) do
		if name == nil or bundleName == name then
			play:Stop(fade)
			n += 1
		end
	end
	return n
end

-- The effects of a hit that landed, at `position` (or where the bundle says). For games that decide hits themselves: turn the automatic
-- ones off on every client with AnimForge.SetEnabled("Hits", false), then call this on the server when a hit counts (every client
-- sees it), or on a client (only that client does).
function AnimForge.Impact(character, name, position)
	AnimForge.Start()
	if IS_SERVER then
		if Plays.remote and Bundles.get(name) then
			Plays.remote:FireAllClients("impact", character, name, position)
		end
		return
	end
	Plays.impact(character, name, position)
end

function AnimForge.Playing(character)
	local out = {}
	for _, play in Plays.plays[character] or {} do
		table.insert(out, play)
	end
	return out
end

-- load tracks (and pool sounds / VFX) before the first play; yields until loaded, at most `timeout` (3) seconds
function AnimForge.Preload(character, names, timeout, theme)
	AnimForge.Start()
	if type(names) == "string" then
		names = { names }
	end
	local rig = Parts.rig(character)
	local loading = {}
	for _, name in names or Bundles.list() do
		local bundle = Bundles.get(name)
		local info = bundle and bundle.Rigs[rig]
		if info then
			if IS_CLIENT or Bundles.uploadedId(bundle, rig) then
				local animation = Bundles.animation(bundle, rig)
				local animator = animation and Parts.animator(character)
				if animator then
					table.insert(loading, trackFor(animator, animation, info))
				end
			end
			local play = newPlay(character, name, bundle, rig, { Theme = theme })
			play.Own = true
			preload(play)
		end
	end
	local deadline = os.clock() + (tonumber(timeout) or 3)
	for _, track in loading do
		while track.Length == 0 and os.clock() < deadline do
			task.wait()
		end
	end
	return #loading
end

function AnimForge.Get(name)
	return Bundles.get(name)
end

function AnimForge.List()
	return Bundles.list()
end

-- nil = back to BuiltinSounds. Returns false (and warns) for a table that is not a provider (SoundProvider.luau)
function AnimForge.SetSoundProvider(provider)
	if provider ~= nil then
		local ok, why = SoundProvider.check(provider)
		if not ok then
			warn("[AnimForge] SetSoundProvider: " .. why)
			return false
		end
	end
	Plays.sounds = provider or BuiltinSounds
	table.clear(Plays.preloaded)
	return true
end

function AnimForge.SetVFXProvider(provider)
	if provider ~= nil then
		local ok, why = VFXProvider.check(provider)
		if not ok then
			warn("[AnimForge] SetVFXProvider: " .. why)
			return false
		end
	end
	Plays.vfx = provider or VFXProvider.Builtin
	table.clear(Plays.preloaded)
	return true
end

-- "Sounds", "VFX" or "Hits" (hit effects by themselves at the Hit marker), on this machine (a client's own settings menu)
function AnimForge.SetEnabled(what, on)
	Plays.enabled[what] = on ~= false
end

function AnimForge.IsEnabled(what)
	return Plays.enabled[what] == true
end

-- effects in slow motion (0.2 = a fifth of the speed), on this machine; play the animation with the same Speed
function AnimForge.SetTimeScale(scale)
	Effects.TimeScale = math.clamp(tonumber(scale) or 1, 0.01, 4)
end

-- one effect by itself, anywhere (clients): AnimForge.Burst("Explosion", CFrame.new(0, 5, 0), { Theme = "blue", Strength = 1.5 })
function AnimForge.Burst(name, cframe, opts)
	if IS_CLIENT then
		opts = opts or {}
		if typeof(cframe) == "Vector3" then
			cframe = CFrame.new(cframe)
		end
		Effects.burst(name, cframe, {
			strength = opts.Strength, theme = opts.Theme, tier = VFXProvider.tier(), ground = Chunks.ground(cframe.Position, nil),
		})
	end
end

-- the built-in effects as normal instances in the folder VFX of this AnimForge folder, to change them with VFX Studio (yours then win
-- over the built-in ones). In Studio's command bar: require(workspace.AnimForge.Runtime).ExportVFX("blue"), with the place your folder is in
function AnimForge.ExportVFX(theme, names)
	local root = script.Parent -- while you build, the folder is still where you dropped it, not in ReplicatedStorage
	if not root:FindFirstChild("Bundles") then
		root = Bundles.root()
	end
	local folder = root:FindFirstChild("VFX")
	if not folder then
		folder = Instance.new("Folder")
		folder.Name = "VFX"
		folder.Parent = root
	end
	local n = 0
	for name in Recipes.Effects do
		local called = theme and theme ~= "white" and name .. "_" .. theme or name
		if (not names or table.find(names, name)) and not folder:FindFirstChild(called) then
			local item = Effects.build(name, theme)
			item.Name = called
			item.Parent = folder
			n += 1
		end
	end
	return n
end

-- 1 low, 2 medium, 3 high (default)
function AnimForge.SetQuality(tier)
	VFXProvider.Quality = math.clamp(math.floor(tonumber(tier) or 3), 1, 3)
end

return AnimForge
