-- Camera around the dummies: front, side, back, 3/4. Drag with the right mouse button (or a finger) to turn, wheel to zoom.
local GuiService = game:GetService("GuiService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")

local Stage = require(script.Parent.Stage)
local Util = require(script.Parent.Util)

local YAW = { Front = 0, Side = -90, Back = 180, ["3/4"] = -40 } -- degrees around the dummies, 0 = looking at their faces, -90 = at their right side
local ROW = { Front = 0, Side = -90, Back = 180, ["3/4"] = -40 } -- how the row of dummies turns along, so that they stand side by side in the picture
local TALL, WIDE = 8.5, 7.5 -- studs that have to fit: height, and width around the outer dummies
local LENS = 20 -- field of view of the fixed cameras: a long lens from far away, so that dummies side by side are seen from almost the same angle

local View = {
	Mode = "Free", -- Free = your own camera
	Space = { Left = 0, Right = 0, Top = 0, Bottom = 0 }, -- pixels covered by panels, so that the dummies stay in the free part
	Changed = Util.signal(),
}

local yaw, pitch, zoom = 0, 8, 1
local ownLens: number? = nil -- the field of view to give back on Free
local held = false

local function focus(): (Vector3, number)
	local list = #Stage.Dummies > 0 and Stage.Dummies or Stage.Extra
	if #list == 0 then
		return (Stage.Origin or CFrame.new()).Position + Vector3.new(0, 3, 0), 4
	end
	local mid = Vector3.zero
	for _, d in list do
		mid += d.Root.Position / #list
	end
	local wide = 0
	for _, d in list do
		wide = math.max(wide, (d.Root.Position - mid).Magnitude)
	end
	return mid + Vector3.new(0, 0.3, 0), wide
end

local function facing(): CFrame
	local d = Stage.Dummies[1] or Stage.Extra[1]
	return d and d.Root.CFrame or Stage.Origin or CFrame.new()
end

-- your own character would stand in the way
local hidden: { [BasePart]: boolean } = {}
local function hideMe(on: boolean)
	local me = Players.LocalPlayer.Character
	if on and me then
		for _, p in me:GetDescendants() do
			if p:IsA("BasePart") then
				hidden[p] = true
				p.LocalTransparencyModifier = 1
			end
		end
	elseif not on then
		for p in hidden do
			p.LocalTransparencyModifier = 0
		end
		hidden = {}
	end
end

local function update()
	local cam = workspace.CurrentCamera
	cam.CameraType = Enum.CameraType.Scriptable
	cam.FieldOfView = LENS
	hideMe(Stage.Mode ~= "Me")
	local at, wide = focus()
	local look = facing().LookVector * Vector3.new(1, 0, 1)
	local dir = CFrame.lookAlong(Vector3.zero, look) * CFrame.Angles(0, math.rad(yaw), 0) * CFrame.Angles(math.rad(pitch), 0, 0)
	-- far enough that everything fits into the part of the screen the panels leave free, and shifted into its middle
	local size, s = cam.ViewportSize, View.Space
	local free = Vector2.new(math.max(size.X - s.Left - s.Right, 80), math.max(size.Y - s.Top - s.Bottom, 80))
	local t = 2 * math.tan(math.rad(cam.FieldOfView / 2)) / size.Y -- studs per pixel and stud of distance
	local d = math.max(TALL / (t * free.Y), (2 * wide + WIDE) / (t * free.X)) * zoom
	local unit = t * d
	cam.CFrame = CFrame.lookAt(at + dir.LookVector * d, at) * CFrame.new(-(s.Left - s.Right) / 2 * unit, (s.Top - s.Bottom) / 2 * unit, 0)
	cam.Focus = CFrame.new(at)
end

function View.set(mode: string)
	if mode == "Free" then
		if View.Mode ~= "Free" then
			RunService:UnbindFromRenderStep("AnimTesterView")
			workspace.CurrentCamera.CameraType = Enum.CameraType.Custom
			-- you respawned under the fixed camera (a rig switch): your own camera would go on following the removed character
			local me, subject = Players.LocalPlayer.Character, workspace.CurrentCamera.CameraSubject
			local humanoid = me and me:FindFirstChildOfClass("Humanoid")
			if humanoid and not (subject and subject:IsDescendantOf(workspace)) then
				workspace.CurrentCamera.CameraSubject = humanoid
			end
			workspace.CurrentCamera.FieldOfView = ownLens or 70
			UserInputService.MouseBehavior = Enum.MouseBehavior.Default
			hideMe(false)
		end
		Stage.turnRow(0)
	else
		yaw, pitch, zoom = YAW[mode] or 0, 8, 1
		Stage.turnRow(ROW[mode] or 0)
		if View.Mode == "Free" then
			ownLens = workspace.CurrentCamera.FieldOfView
			RunService:BindToRenderStep("AnimTesterView", Enum.RenderPriority.Camera.Value + 1, update)
		end
	end
	View.Mode = mode
	View.Changed:Fire(mode)
end

UserInputService.InputBegan:Connect(function(input, used)
	if not used and (input.UserInputType == Enum.UserInputType.MouseButton2 or input.UserInputType == Enum.UserInputType.Touch) then
		held = true
	end
end)
UserInputService.InputEnded:Connect(function(input)
	if input.UserInputType == Enum.UserInputType.MouseButton2 or input.UserInputType == Enum.UserInputType.Touch then
		held = false
	end
end)
UserInputService.InputChanged:Connect(function(input, used)
	if View.Mode == "Free" or used then
		return
	end
	if input.UserInputType == Enum.UserInputType.MouseWheel then
		zoom = math.clamp(zoom * (input.Position.Z > 0 and 0.9 or 1.1), .3, 4)
	elseif held and (input.UserInputType == Enum.UserInputType.MouseMovement or input.UserInputType == Enum.UserInputType.Touch) then
		yaw -= input.Delta.X * 0.4
		pitch = math.clamp(pitch + input.Delta.Y * 0.3, -20, 85)
	end
end)
-- the mouse stays put while turning, like with the normal camera
RunService.PreRender:Connect(function()
	if View.Mode ~= "Free" then
		local want = held and UserInputService.MouseEnabled and not GuiService.MenuIsOpen and Enum.MouseBehavior.LockCurrentPosition or Enum.MouseBehavior.Default
		if UserInputService.MouseBehavior ~= want then
			UserInputService.MouseBehavior = want
		end
	end
end)

return View
