--[[ Equip: puts a tool from ReplicatedStorage.AnimForge.Props into a character's hand the way its animations expect: with Motor6Ds, so
  the animation moves the tool too (a normal Roblox Tool hangs on a Weld, which an animation cannot move). Call it on the server, so
  everyone sees it. The model's Joints folder says how: Part0_R6, Part0_R15, Part1, C0_R6, C0_R15, C1.
]]
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local Bundles = require(script.Parent.Bundles)
local Parts = require(script.Parent.Parts)

local Equip = {}

local held = setmetatable({}, { __mode = "k" }) -- [character] = { [name] = { model, joints } }

function Equip.off(character, name)
	local mine = held[character] or {}
	for key, h in table.clone(mine) do
		if name == nil or key == name then
			mine[key] = nil
			for _, j in h.joints do
				j:Destroy()
			end
			h.model:Destroy()
		end
	end
end

-- `name`: the tool ("Blade"), or a move that uses one ("SwordSlash"). Returns the tool's Model in the character (the one it already
-- holds, if it does), or nil + why
function Equip.on(character, name)
	local bundle = Bundles.get(name)
	name = bundle and bundle.Prop or name
	local mine = held[character]
	if not mine then
		mine = {}
		held[character] = mine
	end
	if mine[name] and mine[name].model.Parent == character then
		return mine[name].model
	end
	local root = ReplicatedStorage:FindFirstChild("AnimForge")
	local props = root and root:FindFirstChild("Props")
	local source = props and props:FindFirstChild(name)
	if not source then
		Bundles.warnOnce("tool:" .. tostring(name), "Equip: no tool '" .. tostring(name) .. "' in ReplicatedStorage.AnimForge.Props")
		return nil, "no tool '" .. tostring(name) .. "' in ReplicatedStorage.AnimForge.Props"
	end
	local rig = Parts.rig(character)
	local model = source:Clone()
	local joints = {}
	for _, c in model.Joints:GetChildren() do
		local a, b = character:FindFirstChild(c:GetAttribute("Part0_" .. rig)), model:FindFirstChild(c:GetAttribute("Part1"), true)
		if a and b then
			local m = Instance.new("Motor6D")
			m.Name = c.Name
			m.Part0, m.Part1 = a, b
			m.C0, m.C1 = c:GetAttribute("C0_" .. rig), c:GetAttribute("C1")
			m.Parent = a
			table.insert(joints, m)
		end
	end
	for _, p in model:GetDescendants() do
		if p:IsA("BasePart") then
			p.CanCollide, p.CanTouch, p.CanQuery, p.Massless, p.Anchored = false, false, false, true, false
		end
	end
	model.Parent = character
	mine[name] = { model = model, joints = joints }
	return model
end

return Equip
