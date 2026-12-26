-- Reads every animation under ReplicatedStorage.AnimKit.Packs (several AnimKit folders are fine: AnimKit, AnimKit2, ...).
-- Layout: Packs.<Pack>[.<Group>...].R6 / .R15.<Animation>. New packs show up without any code change.
local KeyframeSequenceProvider = game:GetService("KeyframeSequenceProvider")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Util = require(script.Parent.Util)

export type Marker = { Name: string, Value: string, Time: number }
export type Info = { Length: number, FPS: number, Frames: number, Loop: boolean, Priority: Enum.AnimationPriority, Markers: { Marker }, Attributes: { [string]: any } }
export type Anim = {
	Pack: string, Group: string, Name: string, Path: string,
	R6: Instance?, R15: Instance?, Info: { [string]: Info },
	Loop: boolean, Length: number, FPS: number, Frames: number, Markers: { Marker }, Attributes: { [string]: any }, -- of R15, or R6 if there is no R15
}

local DEFAULT_FPS = 30

local Library = {
	Packs = {} :: { { Name: string, Anims: { Anim } } },
	Changed = Util.signal(),
}

local infos: { [Instance]: Info } = {}
local ids: { [Instance]: Animation } = {}

local function kits(child: string): { Instance }
	local out = {}
	for _, kit in ReplicatedStorage:GetChildren() do
		if kit.Name:match("^AnimKit%d*$") then
			local f = kit:FindFirstChild(child)
			if f then
				table.insert(out, f)
			end
		end
	end
	return out
end

local function rigOf(sequence: Instance): string
	return if sequence:FindFirstChild("UpperTorso", true) then "R15" else "R6"
end

-- length, markers and so on of one KeyframeSequence (read once, when first needed)
function Library.info(sequence: any): Info
	local info = infos[sequence]
	if info then
		return info
	end
	local attributes = sequence:GetAttributes()
	local length, markers = 0, {}
	if sequence:IsA("KeyframeSequence") then
		for _, k in sequence:GetKeyframes() do
			length = math.max(length, k.Time)
			for _, m in k:GetMarkers() do
				table.insert(markers, { Name = m.Name, Value = m.Value, Time = k.Time })
			end
		end
	end
	table.sort(markers, function(a, b)
		return a.Time < b.Time
	end)
	local fps = tonumber(attributes.FPS) or DEFAULT_FPS
	info = {
		Length = math.max(length, 1 / 60), FPS = fps, Frames = math.round(length * fps), Loop = sequence.Loop, Priority = sequence.Priority,
		Markers = markers, Attributes = attributes,
	}
	infos[sequence] = info
	return info
end

-- an Animation object that plays this KeyframeSequence straight from the place (Studio only, nothing is published)
function Library.animation(sequence: any): Animation
	local a = ids[sequence]
	if not a then
		a = Instance.new("Animation")
		a.Name = sequence.Name
		a.AnimationId = KeyframeSequenceProvider:RegisterKeyframeSequence(sequence)
		ids[sequence] = a
	end
	return a
end

local meta = {
	__index = function(self, key)
		if key == "Info" then
			local t = setmetatable({}, {
				__index = function(_, rig)
					return self[rig] and Library.info(self[rig])
				end,
			})
			rawset(self, "Info", t)
			return t
		elseif key == "Loop" or key == "Length" or key == "FPS" or key == "Frames" or key == "Markers" or key == "Attributes" then
			return Library.info(rawget(self, "R15") or rawget(self, "R6"))[key]
		end
		return nil
	end,
}

function Library.scan()
	local packs, byName, byPath = {}, {}, {}
	for _, root in kits("Packs") do
		for _, seq in root:GetDescendants() do
			if not (seq:IsA("KeyframeSequence") or seq:IsA("CurveAnimation")) then
				continue
			end
			local names, rig = {}, nil
			local p = seq.Parent
			while p and p ~= root do
				if p.Name == "R6" or p.Name == "R15" then
					rig = p.Name
				else
					table.insert(names, 1, p.Name)
				end
				p = p.Parent
			end
			rig = rig or rigOf(seq)
			local packName = names[1] or "Other"
			local group = table.concat(names, "/", 2)
			local path = packName .. "/" .. (group ~= "" and group .. "/" or "") .. seq.Name
			local pack = byName[packName]
			if not pack then
				pack = { Name = packName, Anims = {} }
				byName[packName] = pack
				table.insert(packs, pack)
			end
			local anim = byPath[path]
			if not anim then
				anim = setmetatable({ Pack = packName, Group = group, Name = seq.Name, Path = path }, meta)
				byPath[path] = anim
				table.insert(pack.Anims, anim)
			end
			anim[rig] = seq
		end
	end
	table.sort(packs, function(a, b)
		return a.Name < b.Name
	end)
	for _, pack in packs do
		table.sort(pack.Anims, function(a, b)
			if a.Group ~= b.Group then
				return a.Group < b.Group
			end
			return a.Name < b.Name
		end)
	end
	Library.Packs = packs
end

-- by full path, or by the end of it ("Scythe/Idle", "Idle"). `pack` is searched first
function Library.find(name: string, pack: string?): Anim?
	local best
	for _, p in Library.Packs do
		for _, a in p.Anims do
			if a.Path == name then
				return a
			elseif a.Path:sub(-#name - 1) == "/" .. name and (not best or (a.Pack == pack and best.Pack ~= pack)) then
				best = a
			end
		end
	end
	return best
end

function Library.prop(name: string): Model?
	for _, root in kits("Props") do
		for _, d in root:GetDescendants() do
			if d.Name == name and d:IsA("Model") and d:FindFirstChild("Joints") then
				return d
			end
		end
	end
	return nil
end

-- packs that arrive later (or are still loading) are picked up too
do
	local pending = false
	local function again(d: Instance)
		if pending or not (d:IsA("KeyframeSequence") or d:IsA("CurveAnimation")) then
			return
		end
		pending = true
		task.delay(0.5, function()
			pending = false
			Library.scan()
			Library.Changed:Fire()
		end)
	end
	ReplicatedStorage.DescendantAdded:Connect(again)
	ReplicatedStorage.DescendantRemoving:Connect(again)
end

return Library
