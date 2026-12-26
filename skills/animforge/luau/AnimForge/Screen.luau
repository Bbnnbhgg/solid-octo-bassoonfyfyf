--[[ Screen: effects on the picture and on the body (clients only): impact frame, body flash, camera punch, afterimages, tracers.
  One Highlight for impact frames and one for body flashes, both reused, so Roblox's limit of 31 stays free for the game. ]]
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local Effects = require(script.Parent.Effects)

local Screen = {}

local flash = nil
local highlights = {} -- [kind] = Highlight
local tokens = {} -- [kind] = counter

local function next_(kind)
	tokens[kind] = (tokens[kind] or 0) + 1
	return tokens[kind]
end

local function highlight(kind)
	local h = highlights[kind]
	if not (h and h.Parent) then
		h = Instance.new("Highlight")
		h.Name = "AnimForge" .. kind
		h.Enabled = false
		h.Parent = Effects.stage()
		highlights[kind] = h
	end
	return h
end

-- 1-3 frames of white screen flash + a dark silhouette of the character (strength 0..1)
function Screen.impactFrame(character, duration, strength)
	local player = Players.LocalPlayer
	local gui = player and player:FindFirstChildOfClass("PlayerGui")
	if gui and not (flash and flash.Parent and flash.Parent.Parent) then
		local screen = Instance.new("ScreenGui")
		screen.Name = "AnimForgeFlash"
		screen.IgnoreGuiInset = true
		screen.ResetOnSpawn = false
		screen.DisplayOrder = 50
		flash = Instance.new("Frame")
		flash.Name = "Flash"
		flash.Size = UDim2.fromScale(1, 1)
		flash.BackgroundColor3 = Color3.new(1, 1, 1)
		flash.BackgroundTransparency = 1
		flash.BorderSizePixel = 0
		flash.Parent = screen
		screen.Parent = gui
	end
	local h = highlight("ImpactFrame")
	strength = math.clamp(strength or 0.4, 0, 1)
	local token = next_("ImpactFrame")
	h.DepthMode = Enum.HighlightDepthMode.AlwaysOnTop
	h.FillColor, h.OutlineColor = Color3.new(0, 0, 0), Color3.new(1, 1, 1)
	h.Adornee = character
	h.FillTransparency = 1 - math.clamp(strength * 1.25, 0.2, 1)
	h.OutlineTransparency = 0
	h.Enabled = true
	if flash then
		flash.BackgroundTransparency = 1 - strength * 0.45
	end
	Effects.after(math.clamp(duration or 0.05, 0.016, 0.3), function()
		if tokens.ImpactFrame == token then
			h.Enabled = false
			h.Adornee = nil
			if flash then
				flash.BackgroundTransparency = 1
			end
		end
	end)
end

-- the whole body white for a moment (someone who is hit)
function Screen.bodyFlash(character, duration, themeName, strength)
	local h = highlight("BodyFlash")
	local token = next_("BodyFlash")
	h.DepthMode = Enum.HighlightDepthMode.Occluded
	h.FillColor = Effects.colour("core", Effects.theme(themeName))
	h.Adornee = character
	h.OutlineTransparency = 1
	h.FillTransparency = 1 - math.clamp(strength or 0.85, 0, 1)
	h.Enabled = true
	local seconds = (tonumber(duration) or 0.14) / math.max(Effects.TimeScale, 0.01)
	TweenService:Create(h, TweenInfo.new(seconds, Enum.EasingStyle.Quad, Enum.EasingDirection.In), { FillTransparency = 1 }):Play()
	task.delay(seconds, function()
		if tokens.BodyFlash == token then
			h.Enabled = false
			h.Adornee = nil
		end
	end)
end

-- the camera's view opens `degrees` wider for a moment and comes back
local fovTween, fovBase = nil, nil
function Screen.fov(degrees, duration)
	local camera = workspace.CurrentCamera
	if not camera then
		return
	end
	if not fovTween then
		fovBase = camera.FieldOfView
	else
		fovTween:Cancel()
	end
	camera.FieldOfView = math.clamp(fovBase + degrees, 1, 120)
	local tween = TweenService:Create(camera, TweenInfo.new(duration or 0.25, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { FieldOfView = fovBase })
	fovTween = tween
	tween.Completed:Connect(function(state)
		if state == Enum.PlaybackState.Completed and fovTween == tween then
			fovTween = nil
		end
	end)
	tween:Play()
end

------------------------------------------------------------------------------------------------ afterimages
local ghosts = {} -- pool: { model parts }

local function ghostParts(n)
	for _, g in ghosts do
		if not g.busy and g.folder.Parent then
			for i = #g.parts + 1, n do
				local p = Instance.new("Part")
				p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch, p.CastShadow = true, false, false, false, false
				p.Material = Enum.Material.Neon
				p.Transparency = 1
				p.Parent = g.folder
				g.parts[i] = p
			end
			return g
		end
	end
	local f = Instance.new("Folder")
	f.Name = "Afterimage"
	f.Parent = Effects.stage()
	local g = { folder = f, parts = {}, busy = false }
	table.insert(ghosts, g)
	return ghostParts(n)
end

local function body(character)
	local out = {}
	for _, d in character:GetDescendants() do
		if d:IsA("BasePart") and d.Name ~= "HumanoidRootPart" and d.Transparency < 0.9 and not d:FindFirstAncestorWhichIsA("Accoutrement") then
			table.insert(out, d)
		end
	end
	return out
end

function Screen.prepareGhosts(character, count)
	local n = #body(character)
	local held = {}
	for _ = 1, count or 3 do
		local g = ghostParts(n)
		g.busy = true
		table.insert(held, g)
	end
	for _, g in held do
		g.busy = false
	end
end

-- `count` see-through copies of the pose, one every `every` seconds, each gone after `life` seconds: left behind by a body that moves
-- (a copy waits until the character is 1.7 studs further; one that stands still leaves none)
function Screen.ghosts(character, event)
	local theme = Effects.theme(event.theme)
	local every, life = tonumber(event.every) or 0.05, tonumber(event.life) or 0.28
	local root = character:FindFirstChild("HumanoidRootPart")
	local from = root and root.Position
	for i = 1, tonumber(event.count) or 3 do
		Effects.after(i * every, function()
			if not character:IsDescendantOf(workspace) or not root or (root.Position - from).Magnitude < 1.7 then
				return
			end
			from = root.Position
			local list = body(character)
			local g = ghostParts(#list)
			g.busy = true
			local seconds = life / math.max(Effects.TimeScale, 0.01)
			local colour = Effects.colour("main", theme)
			for k, d in list do
				local p = g.parts[k]
				local size = d.Size
				if d.Name == "Head" then
					size = Vector3.new(math.min(size.X, size.Z), size.Y, math.min(size.X, size.Z)) * 1.02
				end
				p.Size, p.CFrame, p.Color, p.Transparency = size * 0.98, d.CFrame, colour, 0.8
				TweenService:Create(p, TweenInfo.new(seconds, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { Transparency = 1 }):Play()
			end
			task.delay(seconds + 0.02, function()
				g.busy = false
			end)
		end)
	end
end

------------------------------------------------------------------------------------------------ tracer
-- a shot is three lines on one another: the hot core, the glow around it, and the thin smoke that stays where it flew
local LINES = {
	{ name = "Core", wide = { 0.04, 0.16 }, clear = 0, bright = 4, add = 1, z = 0.1 },
	{ name = "Glow", wide = { 0.25, 0.95 }, clear = 0.25, bright = 2.2, add = 1, z = 0 },
	{ name = "Smoke", wide = { 0.5, 0.35 }, clear = 0.55, bright = 1, add = 0.3, z = -0.1, stays = 0.45 },
}
local SOFT = "rbxasset://textures/particles/explosion01_implosion_main.dds" -- its middle row: bright inside, soft to both sides
local FLIGHT, LONG = 0.1, 16 -- seconds from the muzzle to the end, studs of the line
local tracers = {}
local tracerNext = 0

local function tracer()
	tracerNext = tracerNext % 4 + 1
	local t = tracers[tracerNext]
	if t and t.lines[1].Parent then
		return t
	end
	t = { lines = {}, ends = {} }
	for i = 1, 3 do
		t.ends[i] = Instance.new("Attachment")
		t.ends[i].Name = "AnimForgeShot"
		t.ends[i].Parent = workspace.Terrain
	end
	for i, line in LINES do
		local beam = Instance.new("Beam")
		beam.Name = line.name
		beam.Attachment0, beam.Attachment1 = t.ends[line.stays and 3 or 1], t.ends[2]
		beam.FaceCamera = true
		beam.LightEmission, beam.LightInfluence, beam.Brightness, beam.ZOffset = line.add, 0, line.bright, line.z
		beam.Segments = 1
		beam.Texture, beam.TextureMode, beam.TextureLength, beam.TextureSpeed = SOFT, Enum.TextureMode.Wrap, 5000, 0
		beam.Enabled = false
		beam.Parent = t.ends[1]
		t.lines[i] = beam
	end
	tracers[tracerNext] = t
	return t
end

-- it flies from a point along a direction (a shot) and ends at the first thing it meets
function Screen.tracer(from, direction, event, character)
	local theme = event.theme and event.theme ~= "white" and Effects.theme(event.theme) or nil
	local core = theme and Effects.colour("core", theme) or Color3.fromRGB(255, 250, 215)
	local main = theme and Effects.colour("main", theme) or Color3.fromRGB(255, 170, 60)
	local smoke = theme and Effects.colour("smoke", theme) or Color3.fromRGB(225, 225, 230)
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = { character, Effects.stage() }
	local far = tonumber(event.length) or 60
	local hit = workspace:Raycast(from, direction * far, params)
	if hit then
		far = hit.Distance
	end
	local t = tracer()
	if t.loop then
		t.loop:Disconnect()
	end
	for i, colour in { core, main, smoke } do
		t.lines[i].Color = ColorSequence.new(colour)
	end
	t.ends[3].WorldPosition = from
	local gone = 0
	t.loop = RunService.PreRender:Connect(function(dt)
		gone += dt * Effects.TimeScale
		local way = far * (gone + 0.008) / FLIGHT
		local head, back = math.min(way, far), math.min(math.max(way - LONG, 0), far)
		t.ends[1].WorldPosition, t.ends[2].WorldPosition = from + direction * back, from + direction * head
		local over = true
		for i, line in LINES do
			local beam = t.lines[i]
			local left = 1 -- how much of it is still there
			if line.stays then
				left = math.clamp(1 - (gone - FLIGHT) / line.stays, 0, 1)
			elseif back >= far - 0.05 then
				left = 0
			end
			local on = left > 0 and head > 0.1
			if beam.Enabled ~= on then
				beam.Enabled = on
			end
			if on then
				local grow = 1 + (1 - left) * 1.6
				beam.Width0, beam.Width1 = line.wide[1] * grow, line.wide[2] * grow
				local clear = 1 - (1 - line.clear) * left
				beam.Transparency = line.stays and NumberSequence.new(clear) or NumberSequence.new(1, clear)
				beam:SetTextureOffset(0.5) -- (a beam that is switched on forgets it)
				over = false
			end
		end
		if over then
			t.loop:Disconnect()
			t.loop = nil
		end
	end)
end

return Screen
