-- Parts: the logical part names bundle events use (Root, Torso, Head, LeftHand, RightHand, LeftFoot, RightFoot, ...) mapped onto
-- R6 or R15, plus parts of a held prop by their own name (Handle, HandleL). Accessory handles never count as props.
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Parts = {}

Parts.MAP = {
	R6 = {
		Root = "HumanoidRootPart", Torso = "Torso", Head = "Head",
		LeftHand = "Left Arm", RightHand = "Right Arm", LeftFoot = "Left Leg", RightFoot = "Right Leg",
		LeftArm = "Left Arm", RightArm = "Right Arm", LeftLeg = "Left Leg", RightLeg = "Right Leg",
	},
	R15 = {
		Root = "HumanoidRootPart", Torso = "UpperTorso", Head = "Head",
		LeftHand = "LeftHand", RightHand = "RightHand", LeftFoot = "LeftFoot", RightFoot = "RightFoot",
		LeftArm = "LeftLowerArm", RightArm = "RightLowerArm", LeftLeg = "LeftLowerLeg", RightLeg = "RightLowerLeg",
	},
}

local found = setmetatable({}, { __mode = "k" }) -- [character] = { [name] = part }

function Parts.humanoid(character)
	return character and character:FindFirstChildOfClass("Humanoid")
end

-- "R6" or "R15", from Humanoid.RigType (a model without a Humanoid: by its parts)
function Parts.rig(character)
	local humanoid = Parts.humanoid(character)
	if humanoid then
		if humanoid.RigType == Enum.HumanoidRigType.R15 then
			return "R15"
		end
		return "R6"
	end
	if character:FindFirstChild("UpperTorso") then
		return "R15"
	end
	return "R6"
end

local function isPlayerCharacter(character)
	return Players:GetPlayerFromCharacter(character) ~= nil
end

-- the character's Animator. A player's character gets its Animator from the server, so a client waits for it (up to 2 s);
-- the server, and a client for a model it made itself (a tester dummy), adds one when there is none
function Parts.animator(character)
	local humanoid = Parts.humanoid(character)
	local holder = humanoid or character:FindFirstChildOfClass("AnimationController")
	if not holder then
		return nil
	end
	local animator = holder:FindFirstChildOfClass("Animator")
	if animator then
		return animator
	end
	if RunService:IsClient() and isPlayerCharacter(character) then
		animator = holder:WaitForChild("Animator", 2)
		if animator and animator:IsA("Animator") then
			return animator
		end
		return nil
	end
	animator = Instance.new("Animator")
	animator.Parent = holder
	return animator
end

local function isAccessoryPart(part)
	return part:FindFirstAncestorWhichIsA("Accoutrement") ~= nil
end

-- a BasePart of the character by logical name (or by its own name), else the HumanoidRootPart
function Parts.find(character, name, rig)
	if not character then
		return nil
	end
	name = name or "Root"
	local cache = found[character]
	if not cache then
		cache = {}
		found[character] = cache
	end
	local hit = cache[name]
	if hit and hit:IsDescendantOf(character) then
		return hit
	end
	local map = Parts.MAP[rig or Parts.rig(character)] or Parts.MAP.R15
	local part = character:FindFirstChild(map[name] or name)
	if not (part and part:IsA("BasePart")) then
		part = nil
		for _, d in character:GetDescendants() do
			if d.Name == name and d:IsA("BasePart") and not isAccessoryPart(d) then
				part = d
				break
			end
		end
	end
	if part then
		cache[name] = part
		return part
	end
	return character:FindFirstChild("HumanoidRootPart") or character.PrimaryPart
end

-- a point in a part's axes ({x, y, z} from the bundle) in the world
function Parts.point(part, offset)
	if not part then
		return nil
	end
	if type(offset) == "table" and #offset == 3 then
		return part.CFrame:PointToWorldSpace(Vector3.new(offset[1], offset[2], offset[3]))
	end
	return part.Position
end

function Parts.vector(offset)
	if type(offset) == "table" and #offset == 3 then
		return Vector3.new(offset[1], offset[2], offset[3])
	end
	return Vector3.zero
end

return Parts
