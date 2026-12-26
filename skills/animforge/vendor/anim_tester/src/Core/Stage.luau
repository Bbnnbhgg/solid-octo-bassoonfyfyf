-- The dummies in front of you, the props they hold, and your own character wrapped the same way.
local Players = game:GetService("Players")

local Library = require(script.Parent.Library)
local Playback = require(script.Parent.Playback)
local Util = require(script.Parent.Util)

local DISTANCE = 14 -- studs in front of you
local COLOURS = {
	Plain = { Head = Color3.fromRGB(240, 220, 196), Torso = Color3.fromRGB(118, 140, 176), Arm = Color3.fromRGB(240, 220, 196), Leg = Color3.fromRGB(86, 98, 124) },
	Left = { Arm = Color3.fromRGB(96, 158, 250), Leg = Color3.fromRGB(58, 104, 186) },
	Right = { Arm = Color3.fromRGB(246, 128, 96), Leg = Color3.fromRGB(184, 80, 58) },
}

local Stage = {
	Folder = nil :: any,
	Dummies = {} :: { any }, -- on the stage now
	Extra = {} :: { any }, -- made by extensions
	Mode = "None",
	Gap = 8, -- between the R6 and the R15 dummy
	Origin = nil :: CFrame?, -- floor point in the middle of the dummies, looking the way they look
	Turn = 0, -- which way the row of dummies runs (degrees): across the picture of the chosen camera, so that they never hide each other
	Sides = false, -- left side blue, right side red
	Changed = Util.signal(), -- (dummies, moved) moved = the same dummies on another spot
}

local wanted: { [string]: boolean } = {} -- props everyone on the stage holds
local meCache: { [Model]: any } = setmetatable({}, { __mode = "k" }) :: any

function Stage.folder(): Folder
	if not Stage.Folder or not Stage.Folder.Parent then
		Stage.Folder = Util.make("Folder", { Name = "AnimTesterStage", Parent = workspace })
	end
	return Stage.Folder
end

------------------------------------------------------------------------------------------------ floor
local function floorY(at: Vector3): number
	local params = RaycastParams.new()
	local skip = { Stage.folder() }
	for _, p in Players:GetPlayers() do
		if p.Character then
			table.insert(skip, p.Character)
		end
	end
	params.FilterDescendantsInstances = skip
	params.FilterType = Enum.RaycastFilterType.Exclude
	local hit = workspace:Raycast(at + Vector3.new(0, 6, 0), Vector3.new(0, -200, 0), params)
	return hit and hit.Position.Y or at.Y - 3
end

-- height of the root part's middle above the floor when standing
local function standing(dummy): number
	local h = dummy.Humanoid.HipHeight + dummy.Root.Size.Y / 2
	if dummy.Rig == "R6" then
		local leg = dummy.Model:FindFirstChild("Left Leg")
		h += leg and leg.Size.Y or 2
	end
	return h
end

local function flat(cf: CFrame): CFrame
	local look = cf.LookVector * Vector3.new(1, 0, 1)
	if look.Magnitude < 1e-3 then
		look = Vector3.new(0, 0, -1)
	end
	return CFrame.lookAlong(cf.Position, look)
end

-- turns and x/z from cframe, height from the floor
function Stage.place(dummy, cframe: CFrame)
	local cf = flat(cframe)
	local p = cf.Position
	dummy.Root.CFrame = cf.Rotation + Vector3.new(p.X, floorY(p) + standing(dummy), p.Z)
end

local function newOrigin(): CFrame
	local me = Players.LocalPlayer.Character
	local from = me and me:FindFirstChild("HumanoidRootPart")
	local cf = flat(from and from.CFrame or workspace.CurrentCamera.CFrame)
	local p = cf.Position + cf.LookVector * DISTANCE
	return CFrame.lookAlong(Vector3.new(p.X, floorY(p), p.Z), -cf.LookVector)
end

-- a spot on the stage's floor: `forward` the way the dummies look, `right` to their right, turned by `turn` degrees
function Stage.spot(forward: number?, right: number?, turn: number?): CFrame
	local o = Stage.Origin or newOrigin()
	local cf = o * CFrame.new(right or 0, 0, -(forward or 0)) * CFrame.Angles(0, math.rad(turn or 0), 0)
	return cf.Rotation + Vector3.new(cf.X, floorY(cf.Position), cf.Z)
end

------------------------------------------------------------------------------------------------ dummies
local function paint(dummy)
	for _, p in dummy.Model:GetChildren() do
		if p:IsA("BasePart") and p.Name ~= "HumanoidRootPart" then
			local n = p.Name
			local side = Stage.Sides and (n:find("^Left") and COLOURS.Left or n:find("^Right") and COLOURS.Right) or COLOURS.Plain
			local kind = n == "Head" and "Head" or (n:find("Arm") or n:find("Hand")) and "Arm" or (n:find("Leg") or n:find("Foot")) and "Leg" or "Torso"
			p.Color = side[kind] or COLOURS.Plain[kind]
		end
	end
end

local function wrap(model: Model, isMe: boolean)
	local humanoid = model:FindFirstChildOfClass("Humanoid") :: Humanoid
	local animator = humanoid:FindFirstChildOfClass("Animator") or Util.make("Animator", { Parent = humanoid })
	local dummy = {
		Model = model, Rig = humanoid.RigType == Enum.HumanoidRigType.R6 and "R6" or "R15", Root = model:FindFirstChild("HumanoidRootPart"),
		Humanoid = humanoid, Animator = animator, IsMe = isMe, Stage = false, Playing = 0, Pool = {}, Held = {},
	}
	function dummy.Remove()
		Stage.remove(dummy)
	end
	return dummy
end

local function build(rig: string)
	local d = Instance.new("HumanoidDescription")
	d.BodyTypeScale, d.ProportionScale = 0, 0
	local model = Players:CreateHumanoidModelFromDescription(d, (Enum.HumanoidRigType :: any)[rig])
	model.Name = rig .. " dummy"
	local animate = model:FindFirstChild("Animate")
	if animate then
		animate:Destroy()
	end
	local dummy = wrap(model, false)
	dummy.Humanoid.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
	dummy.Humanoid.EvaluateStateMachine = false
	dummy.Root.Anchored = true -- only the root: the torso still moves on its joint
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			p.CanCollide, p.CanTouch, p.CanQuery = false, false, false
		end
	end
	paint(dummy)
	model.Parent = Stage.folder()
	return dummy
end

function Stage.spawn(rig: string, cframe: CFrame)
	local dummy = build(rig)
	Stage.place(dummy, cframe)
	table.insert(Stage.Extra, dummy)
	return dummy
end

function Stage.remove(dummy)
	Playback.stopOn(dummy, 0)
	for _, list in { Stage.Extra, Stage.Dummies } do
		local i = table.find(list, dummy)
		if i then
			table.remove(list, i)
		end
	end
	for name in dummy.Held do
		Stage.unequip(dummy, name)
	end
	if not dummy.IsMe then
		dummy.Model:Destroy()
	end
end

function Stage.clear()
	for _, d in table.clone(Stage.Extra) do
		Stage.remove(d)
	end
end

-- your own character, read fresh every time. While something plays on it, its normal animations are switched off
function Stage.me()
	local model = Players.LocalPlayer.Character
	if not model or not model.Parent or not model:FindFirstChildOfClass("Humanoid") or not model:FindFirstChild("HumanoidRootPart") then
		return nil
	end
	local me = meCache[model]
	if not me then
		me = wrap(model, true)
		local animate
		function me.OnBusy()
			animate = animate or model:FindFirstChild("Animate")
			if animate and animate.Enabled then
				me.Muted = true
				animate.Enabled = false
				for _, t in me.Animator:GetPlayingAnimationTracks() do
					if t.Animation and t.Animation.Parent and t.Animation:IsDescendantOf(animate) then
						t:Stop(0)
					end
				end
			end
		end
		function me.OnIdle()
			if me.Muted and animate then
				me.Muted = false
				animate.Enabled = true
			end
		end
		meCache[model] = me
	end
	return me
end

------------------------------------------------------------------------------------------------ what stands on the stage
local function reequip(dummy)
	for name in wanted do
		Stage.equip(dummy, name)
	end
end

-- puts the dummies in their row: R6 on the left of the picture, R15 on the right
local function line()
	local n = 0
	for _, d in Stage.Dummies do
		n += d.IsMe and 0 or 1
	end
	for i, d in Stage.Dummies do
		if not d.IsMe then
			-- the dummies look at you, so your left is their right
			local side = n == 1 and 0 or (i == 1 and .5 or -.5) * Stage.Gap
			Stage.place(d, (Stage.Origin :: CFrame) * CFrame.Angles(0, math.rad(Stage.Turn), 0) * CFrame.new(side, 0, 0) * CFrame.Angles(0, -math.rad(Stage.Turn), 0))
		end
	end
end

function Stage.turnRow(degrees: number)
	if Stage.Turn ~= degrees then
		Stage.Turn = degrees
		if #Stage.Dummies > 1 then
			line()
			Stage.Changed:Fire(Stage.Dummies, true)
		end
	end
end

function Stage.show(mode: string, again: boolean?)
	if mode == Stage.Mode and not again and mode ~= "Me" then
		return
	end
	Stage.Mode = mode
	for _, d in table.clone(Stage.Dummies) do
		if d.IsMe then
			Playback.stopOn(d, 0)
			for name in d.Held do
				Stage.unequip(d, name)
			end
		else
			Stage.remove(d)
		end
	end
	Stage.Dummies = {}
	local rigs = mode == "Both" and { "R6", "R15" } or (mode == "R6" or mode == "R15") and { mode } or {}
	if #rigs > 0 and not Stage.Origin then
		Stage.Origin = newOrigin()
	end
	for _, rig in rigs do
		local d = build(rig)
		d.Stage = true
		table.insert(Stage.Dummies, d)
	end
	line()
	if mode == "Me" then
		local me = Stage.me()
		if me then
			table.insert(Stage.Dummies, me)
		end
	end
	for _, d in Stage.Dummies do
		reequip(d)
	end
	Stage.Changed:Fire(Stage.Dummies)
end

-- puts the stage in front of you again
function Stage.here()
	Stage.Origin = newOrigin()
	Stage.show(Stage.Mode, true)
end

function Stage.setSides(on: boolean)
	Stage.Sides = on
	for _, list in { Stage.Dummies, Stage.Extra } do
		for _, d in list do
			if not d.IsMe then
				paint(d)
			end
		end
	end
end

------------------------------------------------------------------------------------------------ props
-- Motor6Ds as the prop's Joints folder says: attributes Part0_R6, Part0_R15, Part1, C0_R6, C0_R15, C1
function Stage.equip(dummy, name: string): Model?
	if dummy.Held[name] then
		return dummy.Held[name].Model
	end
	local source = Library.prop(name)
	if not source then
		return nil
	end
	local model = source:Clone()
	local joints = {}
	for _, c in model.Joints:GetChildren() do
		local a, b = dummy.Model:FindFirstChild(c:GetAttribute("Part0_" .. dummy.Rig)), model:FindFirstChild(c:GetAttribute("Part1"), true)
		if a and b then
			table.insert(joints, Util.make("Motor6D", { Name = c.Name, Part0 = a, Part1 = b, C0 = c:GetAttribute("C0_" .. dummy.Rig), C1 = c:GetAttribute("C1"), Parent = a }))
		end
	end
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			p.CanCollide, p.CanTouch, p.CanQuery, p.Massless, p.Anchored = false, false, false, true, false
		end
	end
	model.Parent = dummy.Model
	dummy.Held[name] = { Model = model, Joints = joints }
	return model
end

function Stage.unequip(dummy, name: string)
	local held = dummy.Held[name]
	if held then
		dummy.Held[name] = nil
		for _, j in held.Joints do
			j:Destroy()
		end
		held.Model:Destroy()
	end
end

-- for everyone on the stage, now and after the dummies change
function Stage.equipAll(name: string, on: boolean)
	wanted[name] = on or nil
	for _, d in Stage.Dummies do
		if on then
			Stage.equip(d, name)
		else
			Stage.unequip(d, name)
		end
	end
end

Players.LocalPlayer.CharacterAdded:Connect(function(model)
	if Stage.Mode == "Me" then
		model:WaitForChild("Humanoid", 10)
		model:WaitForChild("HumanoidRootPart", 10)
		Stage.show("Me", true)
	end
end)

return Stage
