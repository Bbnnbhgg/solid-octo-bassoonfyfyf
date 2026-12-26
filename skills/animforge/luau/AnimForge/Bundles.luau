--[[ Bundles: the registry of AnimBundles in ReplicatedStorage.AnimForge.Bundles.

  A bundle is a Folder <Name> (made by `af bundle <clip>`, file Out\Bundles\<Name>.rbxm) holding
    R6, R15     KeyframeSequences (either may be missing)
    Bundle      ModuleScript returning the bundle's data (schema animforge.bundle/1: markers, timing, sound, vfx, prop ...)
  A folder with only KeyframeSequences works too: its markers are read from the KeyframeMarkers and it has no events.

  Animation ids. An uploaded id always wins: attribute AnimationId_R6 / AnimationId_R15 (or AnimationId for both) on the bundle
  folder, set by the owner after they uploaded the animation personally (AnimForge never uploads). Without one, in Studio, the
  KeyframeSequence gets a temporary id from KeyframeSequenceProvider:RegisterKeyframeSequence (works in Studio only); in a live
  game such a bundle cannot play, and Play warns once.
]]
local KeyframeSequenceProvider = game:GetService("KeyframeSequenceProvider")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")

local Bundles = {}
Bundles.RIGS = { "R6", "R15" }

local records = setmetatable({}, { __mode = "k" }) -- [Folder] = record
local warned = {}

function Bundles.warnOnce(key, message)
	if not warned[key] then
		warned[key] = true
		warn("[AnimForge] " .. message)
	end
end

-- ReplicatedStorage.AnimForge (the server makes it when it is missing)
function Bundles.root(wait)
	local root = ReplicatedStorage:FindFirstChild("AnimForge")
	if not root and RunService:IsServer() then
		root = Instance.new("Folder")
		root.Name = "AnimForge"
		root.Parent = ReplicatedStorage
	end
	if not root and wait then
		root = ReplicatedStorage:WaitForChild("AnimForge", 10)
	end
	return root
end

function Bundles.folder()
	local root = Bundles.root(true)
	if not root then
		return nil
	end
	return root:FindFirstChild("Bundles") or root:WaitForChild("Bundles", 5)
end

local function markersOf(sequence)
	local out = {}
	for _, keyframe in sequence:GetChildren() do
		if keyframe:IsA("Keyframe") then
			for _, marker in keyframe:GetMarkers() do
				table.insert(out, { name = marker.Name, value = marker.Value, time = keyframe.Time })
			end
		end
	end
	table.sort(out, function(a, b)
		return a.time < b.time
	end)
	return out
end

local function lengthOf(sequence)
	local length = 0
	for _, keyframe in sequence:GetChildren() do
		if keyframe:IsA("Keyframe") and keyframe.Time > length then
			length = keyframe.Time
		end
	end
	return length
end

local function byMarker(events)
	local out = {}
	for i, e in events do
		if type(e) == "table" and type(e.marker) == "string" then
			e.id = e.id or ("event" .. i)
			out[e.marker] = out[e.marker] or {}
			table.insert(out[e.marker], e)
		end
	end
	return out
end

-- the events as one rig sees them: an event's "R6" / "R15" table wins over its own values
local function forRig(events, rig)
	local out = {}
	for i, e in events do
		if type(e) == "table" then
			e.id = e.id or ("event" .. i)
			local own = e[rig]
			if type(own) == "table" then
				e = table.clone(e)
				for k, v in own do
					e[k] = v
				end
			end
			table.insert(out, e)
		end
	end
	return out
end

-- a rig's events in another theme (Play's Theme): { VFX, VFXByMarker }, made once per theme
function Bundles.look(info, theme)
	if not theme then
		return info
	end
	info.Looks = info.Looks or {}
	local look = info.Looks[theme]
	if not look then
		look = { VFX = {} }
		for _, e in info.VFX do
			e = table.clone(e)
			if e.theme then
				e.theme = theme
			end
			e.id = e.id .. "/" .. theme
			table.insert(look.VFX, e)
		end
		look.VFXByMarker = byMarker(look.VFX)
		info.Looks[theme] = look
	end
	return look
end

local function build(folder)
	local data = {}
	local module = folder:FindFirstChild("Bundle")
	if module and module:IsA("ModuleScript") then
		local ok, result = pcall(require, module)
		if ok and type(result) == "table" then
			data = result
		else
			Bundles.warnOnce("module:" .. folder:GetFullName(), "bundle " .. folder.Name .. ": its Bundle module failed: " .. tostring(result))
		end
	end
	local record = {
		Name = folder.Name, Folder = folder, Data = data,
		Sound = data.sound or {}, VFX = data.vfx or {},
		Prop = data.prop or folder:GetAttribute("Prop"),
		Priority = data.priority, Rigs = {},
	}
	record.SoundByMarker = byMarker(record.Sound)
	for _, rig in Bundles.RIGS do
		local sequence = folder:FindFirstChild(rig)
		if sequence and sequence:IsA("KeyframeSequence") then
			local timing = data.timing and data.timing[rig]
			local info = { Sequence = sequence }
			if timing then
				info.Length, info.Loop, info.Markers = timing.length, timing.loop == true, timing.markers or {}
			else
				info.Length, info.Loop, info.Markers = lengthOf(sequence), sequence.Loop, markersOf(sequence)
			end
			info.Names = {}
			for _, m in info.Markers do
				info.Names[m.name] = true
			end
			info.VFX = forRig(record.VFX, rig)
			info.VFXByMarker = byMarker(info.VFX)
			record.Rigs[rig] = info
		end
	end
	return record
end

-- the bundle called name, or nil
function Bundles.get(name)
	if type(name) ~= "string" then
		return nil
	end
	local folder = Bundles.folder()
	local bundle = folder and folder:FindFirstChild(name)
	if not (bundle and bundle:IsA("Folder")) then
		return nil
	end
	local record = records[bundle]
	if not record then
		record = build(bundle)
		records[bundle] = record
	end
	return record
end

-- forget a bundle's cached data (after its Bundle module was edited while the game runs)
function Bundles.reload(name)
	local folder = Bundles.folder()
	local bundle = folder and folder:FindFirstChild(name)
	if bundle then
		records[bundle] = nil
	end
end

function Bundles.list()
	local out = {}
	local folder = Bundles.folder()
	if folder then
		for _, child in folder:GetChildren() do
			if child:IsA("Folder") then
				table.insert(out, child.Name)
			end
		end
	end
	table.sort(out)
	return out
end

-- the uploaded animation id for a rig, or nil (never guessed: only what the bundle folder's attributes say)
function Bundles.uploadedId(record, rig)
	local id = record.Folder:GetAttribute("AnimationId_" .. rig)
	if id == nil then
		id = record.Folder:GetAttribute("AnimationId")
	end
	if type(id) == "number" and id > 0 then
		return string.format("rbxassetid://%d", id)
	end
	if type(id) == "string" and id ~= "" then
		if id:match("^%d+$") then
			return "rbxassetid://" .. id
		end
		return id
	end
	return nil
end

-- an Animation for a rig (cached): the uploaded id, or in Studio a temporary id. nil + why when it cannot play
function Bundles.animation(record, rig)
	local info = record.Rigs[rig]
	if not info then
		return nil, "bundle " .. record.Name .. " has no " .. rig .. " animation"
	end
	if info.Animation then
		return info.Animation
	end
	local id = Bundles.uploadedId(record, rig)
	if not id then
		if not RunService:IsStudio() then
			return nil, "bundle " .. record.Name .. " has no uploaded " .. rig .. " id (attribute AnimationId_" .. rig
				.. " on its folder); temporary ids only work in Studio"
		end
		local ok, temp = pcall(function()
			return KeyframeSequenceProvider:RegisterKeyframeSequence(info.Sequence)
		end)
		if not ok or type(temp) ~= "string" then
			return nil, "bundle " .. record.Name .. ": RegisterKeyframeSequence failed (" .. tostring(temp) .. ")"
		end
		id = temp
	end
	local animation = Instance.new("Animation")
	animation.Name = record.Name .. "_" .. rig
	animation.AnimationId = id
	info.Animation = animation
	return animation
end

return Bundles
