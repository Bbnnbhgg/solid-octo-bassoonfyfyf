-- AnimForge, try it: in Studio only (a published game never shows it), a small panel with every move in the Bundles folder. Click one: your
-- character does it, with its tool, sounds and effects. Delete this script when you don't need it any more.
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

if not RunService:IsStudio() or script.Parent:GetAttribute("Demo") == false then
	return
end

local AnimForge = require(script.Parent:WaitForChild("Runtime"))
local player = Players.LocalPlayer
local COLOURS = { "white", "blue", "red", "fire", "gold", "green", "purple", "pink", "ice", "lightning", "dark" }
local BACK, CARD, TEXT, SOFT = Color3.fromRGB(24, 26, 33), Color3.fromRGB(40, 43, 54), Color3.fromRGB(240, 242, 248), Color3.fromRGB(150, 156, 172)
local theme, slow, last = nil, false, nil

local function make(class, props, parent)
	local x = Instance.new(class)
	for k, v in props do
		x[k] = v
	end
	x.Parent = parent
	return x
end

local function round(x, r)
	make("UICorner", { CornerRadius = UDim.new(0, r) }, x)
	return x
end

local screen = make("ScreenGui", { Name = "AnimForgeDemo", ResetOnSpawn = false, DisplayOrder = 40 }, player:WaitForChild("PlayerGui"))
local panel = round(make("Frame", { Name = "Panel", AnchorPoint = Vector2.new(0, 1), Position = UDim2.new(0, 12, 1, -12), Size = UDim2.new(0, 214, 0, 330), BackgroundColor3 = BACK,
	BackgroundTransparency = 0.08, BorderSizePixel = 0 }, screen), 12)
make("UISizeConstraint", { MaxSize = Vector2.new(214, 330) }, panel)
make("TextLabel", { Size = UDim2.new(1, -20, 0, 30), Position = UDim2.fromOffset(12, 4), BackgroundTransparency = 1, Text = "Try a move", Font = Enum.Font.GothamBold, TextSize = 16, TextColor3 = TEXT,
	TextXAlignment = Enum.TextXAlignment.Left }, panel)
local list = make("ScrollingFrame", { Name = "Moves", Position = UDim2.fromOffset(8, 36), Size = UDim2.new(1, -16, 1, -122), BackgroundTransparency = 1, BorderSizePixel = 0, ScrollBarThickness = 5,
	CanvasSize = UDim2.new(), AutomaticCanvasSize = Enum.AutomaticSize.Y }, panel)
make("UIListLayout", { Padding = UDim.new(0, 5), SortOrder = Enum.SortOrder.Name }, list)

local function play(name)
	local character = player.Character
	local bundle = AnimForge.Get(name)
	if not character or not bundle then
		return nil
	end
	last = name
	AnimForge.Stop(character, nil, 0)
	AnimForge.Unequip(character)
	if bundle.Prop then
		AnimForge.Equip(character, bundle.Prop)
	end
	AnimForge.Preload(character, name, 2, theme)
	local speed = slow and 0.15 or 1
	AnimForge.SetTimeScale(speed)
	return AnimForge.Play(character, name, { Theme = theme, Speed = speed })
end

local function row(name)
	local b = round(make("TextButton", { Name = name, Size = UDim2.new(1, -8, 0, 30), BackgroundColor3 = CARD, BorderSizePixel = 0, AutoButtonColor = true, Text = name, Font = Enum.Font.GothamMedium,
		TextSize = 14, TextColor3 = TEXT, TextTruncate = Enum.TextTruncate.AtEnd }, list), 8)
	b.Activated:Connect(function()
		play(name)
	end)
end
for _, name in AnimForge.List() do
	row(name)
end

make("TextLabel", { Size = UDim2.new(1, -20, 0, 16), Position = UDim2.new(0, 12, 1, -82), BackgroundTransparency = 1, Text = "Colour", Font = Enum.Font.GothamMedium, TextSize = 12, TextColor3 = SOFT,
	TextXAlignment = Enum.TextXAlignment.Left }, panel)
local dots = make("Frame", { Position = UDim2.new(0, 10, 1, -64), Size = UDim2.new(1, -20, 0, 18), BackgroundTransparency = 1 }, panel)
make("UIListLayout", { FillDirection = Enum.FillDirection.Horizontal, Padding = UDim.new(0, 3), SortOrder = Enum.SortOrder.LayoutOrder }, dots)
local rings = {}
for i, name in COLOURS do
	local c = AnimForge.Themes[name].main
	local b = make("TextButton", { Name = name, LayoutOrder = i, Size = UDim2.fromOffset(15, 15), BackgroundColor3 = Color3.fromRGB(c[1], c[2], c[3]), Text = "", BorderSizePixel = 0 }, dots)
	round(b, 8)
	rings[name] = make("UIStroke", { Color = TEXT, Thickness = 2, Enabled = false }, b)
	b.Activated:Connect(function()
		theme = theme ~= name and name or nil
		for other, ring in rings do
			ring.Enabled = other == theme
		end
		if last then
			play(last)
		end
	end)
end

local slower = round(make("TextButton", { Position = UDim2.new(0, 10, 1, -38), Size = UDim2.new(1, -20, 0, 28), BackgroundColor3 = CARD, BorderSizePixel = 0, Text = "Slow motion: off", Font = Enum.Font.GothamMedium,
	TextSize = 13, TextColor3 = TEXT }, panel), 8)
slower.Activated:Connect(function()
	slow = not slow
	slower.Text = slow and "Slow motion: on" or "Slow motion: off"
	if last then
		play(last)
	end
end)

-- for scripts that look at a move (a test): AnimForgeDemo:Invoke("play", name, { theme =, slow = })
make("BindableFunction", { Name = "Demo" }, screen).OnInvoke = function(what, name, opts)
	if what == "play" then
		opts = opts or {}
		theme, slow = opts.theme, opts.slow == true
		return play(name) ~= nil
	end
	return nil
end
