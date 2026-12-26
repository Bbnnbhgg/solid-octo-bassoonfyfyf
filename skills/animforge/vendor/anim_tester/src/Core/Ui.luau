-- The panel's widgets: dark, flat, finger sized on touch screens. Every widget is a table with Frame, Set, Get, Show and Remove.
local TweenService = game:GetService("TweenService")
local UserInputService = game:GetService("UserInputService")

local Util = require(script.Parent.Util)
local make = Util.make

local hex = Color3.fromHex
local C = {
	Back = hex("16181D"), Panel = hex("1E2128"), Raised = hex("2A2E37"), Line = hex("3A3F4B"),
	Text = hex("F2F4F8"), Dim = hex("A7AEBD"),
	Blue = hex("2F6FDE"), Green = hex("268650"), Red = hex("C9453F"), Gold = hex("F0B429"),
}
local ICONS = "rbxasset://studio_svg_textures/Lua/AnimationEditor/Dark/Standard/" -- Studio's own, the tester only runs in Studio
local IMAGE = { Play = "Preview", Back = "MoveToThePrevious", Next = "MoveToTheNext" }
local FONT = Font.fromEnum(Enum.Font.BuilderSans)
local STRONG = Font.new(FONT.Family, Enum.FontWeight.Bold)
local MONO = Font.fromEnum(Enum.Font.RobotoMono)

local Ui = { C = C, Touch = false }

------------------------------------------------------------------------------------------------ basics
local tipLabel: TextLabel? = nil
local rows: { [Instance]: number } = {}

local function height(factor: number): UDim
	return UDim.new(0, math.round((Ui.Touch and 44 or 32) * factor))
end

-- a row whose height follows the input device (44 px for fingers, 32 px for a mouse)
function Ui.tall(obj, factor: number?)
	rows[obj] = factor or 1
	obj.Size = UDim2.new(obj.Size.X, height(factor or 1))
	obj.Destroying:Once(function()
		rows[obj] = nil
	end)
	return obj
end

function Ui.setTouch(on: boolean)
	Ui.Touch = on
	for obj, f in rows do
		(obj :: any).Size = UDim2.new((obj :: any).Size.X, height(f))
	end
end

function Ui.round(obj, r: number?)
	make("UICorner", { CornerRadius = UDim.new(0, r or 6), Parent = obj })
	return obj
end

function Ui.pad(obj, x: number, y: number?)
	make("UIPadding", { PaddingLeft = UDim.new(0, x), PaddingRight = UDim.new(0, x), PaddingTop = UDim.new(0, y or x), PaddingBottom = UDim.new(0, y or x), Parent = obj })
	return obj
end

function Ui.list(obj, gap: number?, horizontal: boolean?, more: any)
	local l = make("UIListLayout", { Padding = UDim.new(0, gap or 6), FillDirection = horizontal and Enum.FillDirection.Horizontal or Enum.FillDirection.Vertical, SortOrder = Enum.SortOrder.LayoutOrder })
	for k, v in more or {} do
		l[k] = v
	end
	l.Parent = obj
	return l
end

function Ui.frame(parent, size: UDim2, more: any): Frame
	local f = make("Frame", { Size = size, BackgroundTransparency = 1, BorderSizePixel = 0 })
	for k, v in more or {} do
		f[k] = v
	end
	f.Parent = parent
	return f
end

function Ui.text(parent, text: string, more: any): TextLabel
	local t = make("TextLabel", {
		BackgroundTransparency = 1, Text = text, TextColor3 = C.Text, TextSize = 15, FontFace = FONT, Size = UDim2.fromScale(1, 1),
		TextXAlignment = Enum.TextXAlignment.Left, TextTruncate = Enum.TextTruncate.AtEnd,
	})
	for k, v in more or {} do
		if k == "Strong" then
			t.FontFace = STRONG
		elseif k == "Mono" then
			t.FontFace = MONO
		else
			t[k] = v
		end
	end
	t.Parent = parent
	return t
end

-- 16 x 16 symbol in the middle of `parent`
function Ui.icon(parent, name: string): Instance
	local box = Ui.frame(parent, UDim2.fromOffset(16, 16), { AnchorPoint = Vector2.new(.5, .5), Position = UDim2.fromScale(.5, .5), Name = "Icon" })
	local function bar(x, y, w, h, turn)
		Ui.frame(box, UDim2.fromOffset(w, h), { AnchorPoint = Vector2.new(.5, .5), Position = UDim2.fromOffset(x, y), BackgroundTransparency = 0, BackgroundColor3 = C.Text, Rotation = turn or 0 })
	end
	if IMAGE[name] then
		make("ImageLabel", { BackgroundTransparency = 1, Size = UDim2.fromScale(1.5, 1.5), AnchorPoint = Vector2.new(.5, .5), Position = UDim2.fromScale(.5, .5), Image = ICONS .. IMAGE[name] .. "@3x.png", Parent = box })
	elseif name == "Pause" then
		bar(5, 8, 4, 14)
		bar(11, 8, 4, 14)
	elseif name == "Stop" then
		bar(8, 8, 12, 12)
	elseif name == "Close" then
		bar(8, 8, 15, 2, 45)
		bar(8, 8, 15, 2, -45)
	elseif name == "Minimise" then
		bar(8, 12, 12, 2)
	elseif name == "Down" or name == "Right" then
		local down = name == "Down"
		bar(down and 5.5 or 8, down and 8 or 5.5, 8, 2, 45)
		bar(down and 10.5 or 8, down and 8 or 10.5, 8, 2, -45)
	end
	return box
end

local function shade(c: Color3, f: number): Color3
	return f > 0 and c:Lerp(Color3.new(1, 1, 1), f) or c:Lerp(Color3.new(), -f)
end

------------------------------------------------------------------------------------------------ button
local KIND = { Plain = C.Raised, Primary = C.Green, Danger = C.Red, Clear = C.Panel }

-- props: Text, Icon, Kind, Width (px, nil = full width), On (fn), Tip. State: Active (blue), Enabled
function Ui.button(parent, props)
	local b = make("TextButton", {
		Name = props.Name or props.Text or props.Icon, Text = props.Text or "", AutoButtonColor = false, BorderSizePixel = 0, FontFace = props.Strong and STRONG or FONT, TextSize = props.TextSize or 15, TextColor3 = C.Text,
		Size = props.Width and UDim2.fromOffset(props.Width, 32) or UDim2.new(1, 0, 0, 32), LayoutOrder = props.Order or 0, TextTruncate = Enum.TextTruncate.AtEnd,
	})
	Ui.round(b)
	local squeeze = make("UIScale", { Parent = b })
	local kind, active, enabled, hover, down = props.Kind or "Plain", false, true, false, false
	local icon = props.Icon and Ui.icon(b, props.Icon)
	local iconName = props.Icon
	local function paint()
		local base = active and C.Blue or KIND[kind]
		b.BackgroundColor3 = not enabled and C.Panel or down and shade(base, -.2) or hover and shade(base, .12) or base
		b.TextColor3 = enabled and C.Text or C.Dim
		if icon then
			(icon :: any).Visible = true
			for _, d in icon:GetDescendants() do
				if d:IsA("ImageLabel") then
					d.ImageTransparency = enabled and 0 or .6
				elseif d:IsA("Frame") then
					d.BackgroundTransparency = enabled and 0 or .6
				end
			end
		end
	end
	local function press(on: boolean)
		down = on and enabled
		TweenService:Create(squeeze, TweenInfo.new(.08), { Scale = down and .95 or 1 }):Play()
		paint()
	end
	b.MouseEnter:Connect(function()
		hover = not Ui.Touch
		paint()
	end)
	b.MouseLeave:Connect(function()
		hover = false
		press(false)
	end)
	b.InputBegan:Connect(function(i)
		if i.UserInputType == Enum.UserInputType.MouseButton1 or i.UserInputType == Enum.UserInputType.Touch then
			press(true)
		end
	end)
	b.InputEnded:Connect(function(i)
		if i.UserInputType == Enum.UserInputType.MouseButton1 or i.UserInputType == Enum.UserInputType.Touch then
			press(false)
		end
	end)
	local w = { Frame = b, Button = b }
	b.Activated:Connect(function()
		if enabled and w.On then
			w.On()
		end
	end)
	w.On = props.On
	function w.Set(text)
		b.Text = tostring(text)
	end
	function w.Get()
		return b.Text
	end
	function w.Icon(name: string)
		if name ~= iconName then
			iconName = name
			if icon then
				icon:Destroy()
			end
			icon = Ui.icon(b, name)
			paint()
		end
	end
	function w.Active(on: boolean)
		if active ~= on then
			active = on
			paint()
		end
	end
	function w.Enable(on: boolean)
		if enabled ~= on then
			enabled = on
			b.Active, b.Interactable = on, on
			paint()
		end
	end
	function w.Show(on: boolean)
		b.Visible = on
	end
	function w.Remove()
		b:Destroy()
	end
	paint()
	b.Parent = parent
	Ui.tall(b, props.Tall)
	return w
end

------------------------------------------------------------------------------------------------ controls for the packs
local function control(frame, set, get)
	return {
		Frame = frame, Set = set, Get = get,
		Show = function(on: boolean)
			frame.Visible = on
		end,
		Remove = function()
			frame:Destroy()
		end,
	}
end

-- a short explanation while the mouse rests on obj. Touch screens have no hover, so there it never shows: every control must make sense without it
function Ui.tip(obj: GuiObject, text: string)
	obj.MouseEnter:Connect(function()
		local gui = obj:FindFirstAncestorWhichIsA("LayerCollector")
		if Ui.Touch or not gui then
			return
		end
		if not (tipLabel and tipLabel.Parent == gui) then
			if tipLabel then
				tipLabel:Destroy()
			end
			tipLabel = Ui.text(gui, "", {
				Name = "Tip", AutomaticSize = Enum.AutomaticSize.XY, Size = UDim2.fromOffset(0, 0), BackgroundTransparency = 0, BackgroundColor3 = C.Back,
				TextSize = 14, TextTruncate = Enum.TextTruncate.None, ZIndex = 50,
			})
			Ui.round(tipLabel, 4)
			Ui.pad(tipLabel, 8, 4)
			make("UIStroke", { Color = C.Line, Thickness = 1, ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Parent = tipLabel })
		end
		local l = tipLabel :: TextLabel
		local g, p, s = (gui :: any).AbsolutePosition, obj.AbsolutePosition, obj.AbsoluteSize
		local right = p.X - g.X > (gui :: any).AbsoluteSize.X / 2
		l.Text = text
		l.AnchorPoint = Vector2.new(right and 1 or 0, 0)
		l.Position = UDim2.fromOffset((right and p.X + s.X or p.X) - g.X, p.Y + s.Y + 4 - g.Y)
		l.Visible = true
	end)
	obj.MouseLeave:Connect(function()
		if tipLabel then
			tipLabel.Visible = false
		end
	end)
	obj.Destroying:Connect(function()
		if tipLabel then
			tipLabel.Visible = false
		end
	end)
end

-- a control that is hidden under a resting mouse gets no MouseLeave until the mouse moves: the panel calls this when it closes
function Ui.hideTip()
	if tipLabel then
		tipLabel.Visible = false
	end
end

function Ui.section(parent, title: string)
	local f = Ui.frame(parent, UDim2.new(1, 0, 0, 24), { Name = "Section" })
	local t = Ui.text(f, title, { Strong = true, TextSize = 14, TextColor3 = C.Dim, TextYAlignment = Enum.TextYAlignment.Bottom })
	return control(f, function(v)
		t.Text = tostring(v)
	end, function()
		return t.Text
	end)
end

function Ui.note(parent, text: string)
	local t = Ui.text(parent, text, { TextColor3 = C.Dim, TextSize = 14, TextWrapped = true, TextTruncate = Enum.TextTruncate.None, AutomaticSize = Enum.AutomaticSize.Y, Size = UDim2.fromScale(1, 0) })
	t.Visible = text ~= ""
	return control(t, function(v)
		t.Text = tostring(v)
		t.Visible = t.Text ~= ""
	end, function()
		return t.Text
	end)
end

function Ui.toggle(parent, text: string, on: boolean, fn)
	local b = Ui.button(parent, { Text = "", Name = text })
	Ui.text(b.Frame, text, { Position = UDim2.fromOffset(10, 0), Size = UDim2.new(1, -62, 1, 0) })
	local track = Ui.round(Ui.frame(b.Frame, UDim2.fromOffset(36, 20), { AnchorPoint = Vector2.new(1, .5), Position = UDim2.new(1, -10, .5, 0), BackgroundTransparency = 0 }), 10)
	local knob = Ui.round(Ui.frame(track, UDim2.fromOffset(16, 16), { AnchorPoint = Vector2.new(0, .5), BackgroundTransparency = 0, BackgroundColor3 = C.Text }), 8)
	local value = on == true
	local function paint(quick: boolean?)
		local info = TweenInfo.new(quick and 0 or .12)
		TweenService:Create(track, info, { BackgroundColor3 = value and C.Blue or C.Line }):Play()
		TweenService:Create(knob, info, { Position = UDim2.new(0, value and 18 or 2, .5, 0) }):Play()
	end
	paint(true)
	b.On = function()
		value = not value
		paint()
		fn(value)
	end
	return control(b.Frame, function(v)
		value = v == true
		paint()
	end, function()
		return value
	end)
end

-- one of a few, side by side (two rows when there are many)
function Ui.choice(parent, text: string?, options: { string }, value: string?, fn, perRow: number?)
	local n = perRow or (#options > 5 and math.ceil(#options / 2) or #options)
	local f = Ui.frame(parent, UDim2.fromScale(1, 0), { AutomaticSize = Enum.AutomaticSize.Y, Name = text or "Choice" })
	Ui.list(f, 4)
	if text and text ~= "" then
		Ui.text(f, text, { Size = UDim2.new(1, 0, 0, 20), TextColor3 = C.Dim, TextSize = 14, LayoutOrder = -1 })
	end
	local buttons = {}
	local row
	local function paint()
		for o, b in buttons do
			b.Active(o == value)
		end
	end
	for i, o in options do
		if (i - 1) % n == 0 then
			row = Ui.tall(Ui.frame(f, UDim2.fromScale(1, 0), { LayoutOrder = i }))
			Ui.list(row, 4, true, { HorizontalFlex = Enum.UIFlexAlignment.Fill })
		end
		local b = Ui.button(row, { Text = o, Width = 10, Order = i, TextSize = 14 })
		b.On = function()
			value = o
			paint()
			fn(o)
		end
		buttons[o] = b
	end
	paint()
	return control(f, function(v)
		value = v
		paint()
	end, function()
		return value
	end)
end

-- drag area: calls fn(0..1, phase, x) with phase "Start", "Move" or "End" and x = pointer in pixels
function Ui.drag(obj: GuiObject, fn)
	local held: InputObject? = nil
	local function at(i: InputObject): number
		return math.clamp((i.Position.X - obj.AbsolutePosition.X) / math.max(obj.AbsoluteSize.X, 1), 0, 1)
	end
	obj.InputBegan:Connect(function(i)
		if not held and (i.UserInputType == Enum.UserInputType.MouseButton1 or i.UserInputType == Enum.UserInputType.Touch) then
			held = i
			fn(at(i), "Start", i.Position.X)
		end
	end)
	local a = UserInputService.InputChanged:Connect(function(i)
		if held and (i == held or (held.UserInputType == Enum.UserInputType.MouseButton1 and i.UserInputType == Enum.UserInputType.MouseMovement)) then
			fn(at(i), "Move", i.Position.X)
		end
	end)
	local b = UserInputService.InputEnded:Connect(function(i)
		if held and i == held then
			held = nil
			fn(at(i), "End", i.Position.X)
		end
	end)
	obj.Destroying:Once(function()
		a:Disconnect()
		b:Disconnect()
	end)
end

function Ui.slider(parent, text: string, range, fn)
	local f = Ui.frame(parent, UDim2.new(1, 0, 0, 0), { AutomaticSize = Enum.AutomaticSize.Y, Name = text })
	Ui.list(f, 0)
	local head = Ui.frame(f, UDim2.new(1, 0, 0, 20))
	Ui.text(head, text, { TextSize = 14, TextColor3 = C.Dim })
	local read = Ui.text(head, "", { Mono = true, TextSize = 13, TextXAlignment = Enum.TextXAlignment.Right })
	local hit = Ui.tall(Ui.frame(f, UDim2.new(1, 0, 0, 32), { LayoutOrder = 1, Active = true }), .8)
	local track = Ui.round(Ui.frame(hit, UDim2.new(1, 0, 0, 6), { AnchorPoint = Vector2.new(0, .5), Position = UDim2.fromScale(0, .5), BackgroundTransparency = 0, BackgroundColor3 = C.Line }), 3)
	local fill = Ui.round(Ui.frame(track, UDim2.fromScale(0, 1), { BackgroundTransparency = 0, BackgroundColor3 = C.Blue }), 3)
	local knob = Ui.round(Ui.frame(track, UDim2.fromOffset(16, 16), { AnchorPoint = Vector2.new(.5, .5), BackgroundTransparency = 0, BackgroundColor3 = C.Text }), 8)
	local lo, hi, step = range.Min or 0, range.Max or 1, range.Step or 0
	local value = range.Value or lo
	local function paint()
		local a = (value - lo) / math.max(hi - lo, 1e-9)
		fill.Size = UDim2.fromScale(a, 1)
		knob.Position = UDim2.fromScale(a, .5)
		read.Text = step >= 1 and ("%d"):format(value) or ("%.2f"):format(value)
	end
	paint()
	Ui.drag(hit, function(a)
		local v = lo + (hi - lo) * a
		v = step > 0 and math.clamp(lo + math.round((v - lo) / step) * step, lo, hi) or v
		if v ~= value then
			value = v
			paint()
			fn(v)
		end
	end)
	return control(f, function(v)
		value = math.clamp(v, lo, hi)
		paint()
	end, function()
		return value
	end)
end

function Ui.scroll(parent, size: UDim2, more: any): ScrollingFrame
	local s = make("ScrollingFrame", {
		Size = size, BackgroundTransparency = 1, BorderSizePixel = 0, CanvasSize = UDim2.new(), AutomaticCanvasSize = Enum.AutomaticSize.Y,
		ScrollBarThickness = 5, ScrollBarImageColor3 = C.Line, ScrollingDirection = Enum.ScrollingDirection.Y, VerticalScrollBarInset = Enum.ScrollBarInset.ScrollBar,
	})
	for k, v in more or {} do
		s[k] = v
	end
	s.Parent = parent
	return s
end

return Ui
