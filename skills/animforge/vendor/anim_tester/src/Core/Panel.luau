-- The ScreenGui: animation list, transport bar, view buttons, pack controls and marker log.
-- Wide screens: list on the left, the rest on the right, transport at the bottom. Phones: one dock with tabs, transport next to it (above it when upright).
local GuiService = game:GetService("GuiService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local StarterGui = game:GetService("StarterGui")
local UserInputService = game:GetService("UserInputService")

local Library = require(script.Parent.Library)
local Playback = require(script.Parent.Playback)
local Stage = require(script.Parent.Stage)
local Ui = require(script.Parent.Ui)
local Util = require(script.Parent.Util)
local View = require(script.Parent.View)

local C, make = Ui.C, Util.make
local SPEEDS = { 0.1, 0.25, 0.5, 1, 2 }
local LOG_LINES = 60
local MANY = 40 -- from this many animations on, packs start folded

local Panel = { Open = false, Minimised = false, Toggled = Util.signal() }

local app
local gui: ScreenGui
local scaler: UIScale
local pill, dock, side, bar -- open button, left dock, right dock, transport
local head, dockBody, sideScroll, tabs
local pages, tabButtons = {}, {}
local tab = "List"
local layout = ""
local packAreas: { [string]: Frame } = {}
local packHas = false
local listRows, folded = {}, {}
local logCount = 0

------------------------------------------------------------------------------------------------ list
local listScroll, search, listNote

local function rowFor(anim, order: number, indent: number)
	local b = Ui.button(listScroll, { Name = anim.Path, Text = "", Kind = "Clear", Order = order })
	b.On = function()
		app.Select(anim, true)
	end
	Ui.text(b.Frame, anim.Name, { Position = UDim2.fromOffset(10 + indent, 0), Size = UDim2.new(1, -84 - indent, 1, 0) })
	for i, rig in { "R15", "R6" } do
		Ui.round(Ui.text(b.Frame, rig, {
			AnchorPoint = Vector2.new(1, .5), Position = UDim2.new(1, -6 - (i - 1) * 36, .5, 0), Size = UDim2.fromOffset(32, 18), TextXAlignment = Enum.TextXAlignment.Center, TextSize = 12,
			TextColor3 = C.Text, BackgroundTransparency = 0, BackgroundColor3 = C.Line, Visible = anim[rig] ~= nil,
		}), 4)
	end
	listRows[anim.Path] = b
	b.Active(app.Selected ~= nil and app.Selected.Path == anim.Path)
end

local function header(text: string, key: string, order: number, indent: number, count: number)
	local b = Ui.button(listScroll, { Name = key, Text = "", Kind = "Clear", Order = order, Tall = .9 })
	local arrow = Ui.frame(b.Frame, UDim2.fromOffset(16, 16), { AnchorPoint = Vector2.new(0, .5), Position = UDim2.new(0, 4 + indent, .5, 0) })
	Ui.icon(arrow, folded[key] and "Right" or "Down")
	Ui.text(b.Frame, text, { Strong = true, Position = UDim2.fromOffset(26 + indent, 0), Size = UDim2.new(1, -70 - indent, 1, 0), TextColor3 = indent > 0 and C.Dim or C.Text, TextSize = indent > 0 and 14 or 15 })
	Ui.text(b.Frame, tostring(count), { TextColor3 = C.Dim, TextSize = 13, TextXAlignment = Enum.TextXAlignment.Right, Size = UDim2.new(1, -8, 1, 0) })
	b.On = function()
		folded[key] = not folded[key]
		Panel.refreshList()
	end
end

function Panel.refreshList()
	local top = listScroll.CanvasPosition
	for _, c in listScroll:GetChildren() do
		if c:IsA("GuiButton") then
			c:Destroy()
		end
	end
	listRows = {}
	local word = search.Text:lower()
	local total, shown, order = 0, 0, 0
	for _, pack in Library.Packs do
		total += #pack.Anims
	end
	for _, pack in Library.Packs do
		if folded[pack.Name] == nil then
			folded[pack.Name] = total > MANY and #Library.Packs > 1 and not (app.Selected and app.Selected.Pack == pack.Name)
		end
		local hits = {}
		for _, a in pack.Anims do
			if word == "" or a.Path:lower():find(word, 1, true) then
				table.insert(hits, a)
			end
		end
		if #hits > 0 then
			order += 1
			header(pack.Name, pack.Name, order, 0, #hits)
			if word ~= "" or not folded[pack.Name] then
				local group
				for _, a in hits do
					local key = pack.Name .. "/" .. a.Group
					if a.Group ~= group then
						group = a.Group
						if group ~= "" then
							local n = 0
							for _, o in hits do
								n += o.Group == group and 1 or 0
							end
							order += 1
							header(group, key, order, 10, n)
						end
					end
					if word ~= "" or group == "" or not folded[key] then
						order += 1
						shown += 1
						rowFor(a, order, group ~= "" and 22 or 12)
					end
				end
			end
		end
	end
	search.PlaceholderText = ("Search %d animation%s"):format(total, total == 1 and "" or "s")
	listNote.Visible = total == 0 or (shown == 0 and word ~= "")
	listNote.Text = total == 0 and "No animations yet. Put a pack into ReplicatedStorage.AnimKit.Packs and it shows up here." or "Nothing is called that."
	listScroll.CanvasPosition = top
end

local function buildList(parent)
	local page = Ui.frame(parent, UDim2.fromScale(1, 1), { Name = "List" })
	local field = Ui.tall(Ui.round(Ui.frame(page, UDim2.fromScale(1, 0), { BackgroundTransparency = 0, BackgroundColor3 = C.Back, Name = "Search" })))
	search = make("TextBox", {
		BackgroundTransparency = 1, Position = UDim2.fromOffset(10, 0), Size = UDim2.new(1, -20, 1, 0), Text = "", PlaceholderColor3 = C.Dim, TextColor3 = C.Text, TextSize = 15, FontFace = Font.fromEnum(Enum.Font.BuilderSans),
		TextXAlignment = Enum.TextXAlignment.Left, ClearTextOnFocus = false, ClipsDescendants = true, Parent = field,
	})
	search:GetPropertyChangedSignal("Text"):Connect(Panel.refreshList)
	listScroll = Ui.scroll(page, UDim2.new(1, 0, 1, -38), { Name = "Rows" })
	local function fit()
		local h = field.Size.Y.Offset + 6
		listScroll.Position, listScroll.Size = UDim2.fromOffset(0, h), UDim2.new(1, 0, 1, -h)
	end
	field:GetPropertyChangedSignal("Size"):Connect(fit)
	fit()
	Ui.list(listScroll, 2)
	listNote = Ui.text(listScroll, "", { TextColor3 = C.Dim, TextSize = 14, TextWrapped = true, TextTruncate = Enum.TextTruncate.None, AutomaticSize = Enum.AutomaticSize.Y, Size = UDim2.fromScale(1, 0), Visible = false })
	return page
end

------------------------------------------------------------------------------------------------ view, pack controls, log
local function auto(parent, name: string, order: number): Frame
	local f = Ui.frame(parent, UDim2.fromScale(1, 0), { AutomaticSize = Enum.AutomaticSize.Y, Name = name, LayoutOrder = order })
	Ui.list(f, 6)
	return f
end

local RIG = { R6 = "R6", R15 = "R15", Compare = "Both", Me = "Me" }

local function buildView(parent)
	local page = auto(parent, "View", 1)
	local function add(c, order)
		c.Frame.LayoutOrder = order
		return c
	end
	add(Ui.section(page, "Dummies"), 1)
	local rigChoice = add(Ui.choice(page, nil, { "R6", "R15", "Compare", "Me" }, "Compare", function(o)
		app.Show(RIG[o])
	end), 2)
	add(Ui.section(page, "Camera"), 3)
	local viewChoice = add(Ui.choice(page, nil, { "Front", "Side", "Back", "3/4", "Free" }, "Free", View.set, 5), 4)
	add(Ui.toggle(page, "Colour left and right side", false, Stage.setSides), 5)
	add(Ui.button(page, { Text = "Move in front of me", On = Stage.here }), 6)
	View.Changed:Connect(viewChoice.Set)
	Stage.Changed:Connect(function()
		for o, m in RIG do
			if m == Stage.Mode then
				rigChoice.Set(o)
			end
		end
	end)
	return page
end

-- the area of one pack's own controls (made when an extension asks for it)
function Panel.area(pack: string): Frame
	if not packAreas[pack] then
		packAreas[pack] = auto(pages.Pack, pack, 1)
		packAreas[pack].Visible = app.Selected ~= nil and app.Selected.Pack == pack
	end
	return packAreas[pack]
end

function Panel.showPack(pack: string?)
	packHas = false
	for name, area in packAreas do
		area.Visible = name == pack
		packHas = packHas or area.Visible
	end
	pages.PackEmpty.Show(not packHas)
	Panel.arrange()
end

local logScroll
function Panel.clearLog()
	for _, c in logScroll:GetChildren() do
		if c:IsA("TextLabel") then
			c:Destroy()
		end
	end
end

local function buildLog(parent)
	local page = Ui.frame(parent, UDim2.new(1, 0, 0, 220), { Name = "Log", LayoutOrder = 3 })
	local top = Ui.frame(page, UDim2.new(1, 0, 0, 28))
	Ui.text(top, "Markers", { Strong = true, TextSize = 14, TextColor3 = C.Dim })
	local clear = Ui.button(top, { Text = "Clear", Width = 64, TextSize = 14, On = Panel.clearLog })
	clear.Frame.AnchorPoint, clear.Frame.Position = Vector2.new(1, 0), UDim2.fromScale(1, 0)
	local box = Ui.round(Ui.frame(page, UDim2.new(1, 0, 1, -38), { BackgroundTransparency = 0, BackgroundColor3 = C.Back }))
	local function fit()
		local h = clear.Frame.Size.Y.Offset + 4
		top.Size, box.Position, box.Size = UDim2.new(1, 0, 0, h - 4), UDim2.fromOffset(0, h), UDim2.new(1, 0, 1, -h)
	end
	clear.Frame:GetPropertyChangedSignal("Size"):Connect(fit)
	fit()
	logScroll = Ui.scroll(box, UDim2.new(1, -12, 1, -8), { Position = UDim2.fromOffset(8, 4) })
	Ui.list(logScroll, 1)
	return page
end

-- newest line on top
function Panel.log(text: string, colour: Color3?)
	logCount += 1
	Ui.text(logScroll, text, { Mono = true, TextSize = 13, TextColor3 = colour or C.Dim, Size = UDim2.new(1, 0, 0, 18), LayoutOrder = -logCount, Name = "Line" })
	local lines = {}
	for _, c in logScroll:GetChildren() do
		if c:IsA("TextLabel") then
			table.insert(lines, c)
		end
	end
	if #lines > LOG_LINES then
		table.sort(lines, function(a, b)
			return a.LayoutOrder < b.LayoutOrder
		end)
		for i = LOG_LINES + 1, #lines do
			lines[i]:Destroy()
		end
	end
end

------------------------------------------------------------------------------------------------ transport
local play, stop, back, forward, loop, speedRow
local speeds = {}
local title, readout, track, handle, done, ticks
local ticksFor: any = nil

local function buildBar(parent)
	bar = Ui.round(Ui.frame(parent, UDim2.fromOffset(600, 0), { AutomaticSize = Enum.AutomaticSize.Y, BackgroundTransparency = 0, BackgroundColor3 = C.Panel, Name = "Transport", Active = true }), 10)
	make("UIStroke", { Color = C.Line, Parent = bar })
	Ui.pad(bar, 12, 8)
	Ui.list(bar, 4, false, { HorizontalAlignment = Enum.HorizontalAlignment.Center })
	local top = Ui.frame(bar, UDim2.new(1, 0, 0, 22), { LayoutOrder = 1 })
	title = Ui.text(top, "Pick an animation", { Strong = true, TextSize = 16, Size = UDim2.fromScale(.36, 1) })
	readout = Ui.text(top, "", { Mono = true, TextSize = 14, TextXAlignment = Enum.TextXAlignment.Right, Position = UDim2.fromScale(.36, 0), Size = UDim2.fromScale(.64, 1), RichText = true, TextTruncate = Enum.TextTruncate.None })

	local hit = Ui.tall(Ui.frame(bar, UDim2.fromScale(1, 0), { LayoutOrder = 2, Active = true, Name = "Scrub" }), .85)
	track = Ui.frame(hit, UDim2.new(1, -8, 0, 10), { AnchorPoint = Vector2.new(.5, .5), Position = UDim2.fromScale(.5, .5) })
	Ui.round(Ui.frame(track, UDim2.fromScale(1, 1), { BackgroundTransparency = 0, BackgroundColor3 = C.Line }), 5)
	done = Ui.round(Ui.frame(track, UDim2.fromScale(0, 1), { BackgroundTransparency = 0, BackgroundColor3 = C.Blue }), 5)
	ticks = Ui.frame(track, UDim2.fromScale(1, 1), { ZIndex = 2 })
	handle = Ui.round(Ui.frame(track, UDim2.fromOffset(6, 24), { AnchorPoint = Vector2.new(.5, .5), Position = UDim2.fromScale(0, .5), BackgroundTransparency = 0, BackgroundColor3 = C.Text, ZIndex = 3 }), 3)
	local running = false
	Ui.drag(hit, function(_, phase, x)
		if phase == "Start" then
			running = Playback.Main ~= nil and not Playback.Paused and not Playback.Main.Finished
			Playback.setPaused(true)
		end
		app.Scrub(math.clamp((x - track.AbsolutePosition.X) / math.max(track.AbsoluteSize.X, 1), 0, 1))
		if phase == "End" and running then
			Playback.setPaused(false)
		end
	end)

	local row = Ui.frame(bar, UDim2.fromScale(1, 0), { AutomaticSize = Enum.AutomaticSize.Y, LayoutOrder = 3, Name = "Buttons" })
	Ui.list(row, 5, true, { Wraps = true, HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })
	play = Ui.button(row, { Icon = "Play", Kind = "Primary", Width = 64, Order = 1, Name = "Play", On = app.Toggle })
	stop = Ui.button(row, { Icon = "Stop", Width = 44, Order = 2, Name = "Stop", On = app.Stop })
	back = Ui.button(row, { Icon = "Back", Width = 44, Order = 3, Name = "Frame back", On = function()
		app.Step(-1)
	end })
	forward = Ui.button(row, { Icon = "Next", Width = 44, Order = 4, Name = "Frame forward", On = function()
		app.Step(1)
	end })
	loop = Ui.button(row, { Text = "Loop", Width = 56, Order = 5, On = function()
		Playback.setLoop(not app.Looping())
	end })
	-- the speeds in a row of their own: next to the other buttons when there is room, else across the whole bar below them
	speedRow = Ui.frame(row, UDim2.fromOffset(0, 0), { AutomaticSize = Enum.AutomaticSize.XY, LayoutOrder = 6, Name = "Speeds" })
	Ui.list(speedRow, 5, true, { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })
	for i, s in SPEEDS do
		speeds[s] = Ui.button(speedRow, { Text = s .. "x", Width = 48, Order = i, TextSize = 14, On = function()
			Playback.setSpeed(s)
		end })
	end
end

function Panel.refreshBar()
	local p = Playback.Main
	local anim = p and p.Anim or app.Selected
	title.Text = anim and (anim.Group ~= "" and anim.Group .. " / " or "") .. anim.Name or "Pick an animation"
	play.Icon(p and not Playback.Paused and not p.Finished and "Pause" or "Play")
	local can = anim ~= nil
	play.Enable(can)
	stop.Enable(p ~= nil)
	back.Enable(can)
	forward.Enable(can)
	loop.Active(app.Looping())
	for s, b in speeds do
		b.Active(math.abs(Playback.Speed - s) < 1e-6)
	end
	if ticksFor ~= p then
		ticksFor = p
		ticks:ClearAllChildren()
		local n = p and math.min(#p.Items, 2) or 1
		for i, item in p and p.Items or {} do
			for _, m in item.Info.Markers do -- two rigs: the first one's ticks above the line, the second one's below
				Ui.frame(ticks, UDim2.fromOffset(3, n > 1 and 8 or 16), {
					AnchorPoint = Vector2.new(.5, .5), Position = UDim2.new(m.Time / p.Length, 0, .5, n > 1 and (i % 2 == 1 and -5 or 5) or 0), BackgroundTransparency = 0, BackgroundColor3 = C.Gold, Name = m.Name,
				})
			end
		end
	end
end

local function frameUpdate()
	local p = Playback.Main
	if not p or not p.Items[1] then
		local a = app.Selected
		readout.Text = a and ("%.3f s   %d frames"):format(a.Length, a.Frames) or ""
		done.Size, handle.Position = UDim2.fromScale(0, 1), UDim2.fromScale(0, .5)
		return
	end
	local t, f, n = Playback.where(p)
	done.Size, handle.Position = UDim2.fromScale(t / p.Length, 1), UDim2.fromScale(t / p.Length, .5)
	local mark = "" -- the marker under the playhead while looking at single frames
	if Playback.Paused then
		for _, item in p.Items do
			for _, m in item.Info.Markers do
				if math.abs(m.Time - t) < .5 / item.Info.FPS then
					mark ..= m.Name .. (#p.Items > 1 and " " .. item.Dummy.Rig or "") .. "  "
				end
			end
		end
	end
	readout.Text = (mark ~= "" and '<font color="#F0B429">' .. mark .. "</font>" or "") .. ("%.3f / %.3f s   frame %d / %d"):format(t, p.Length, f, n)
end

------------------------------------------------------------------------------------------------ layout
local function shell(name: string): Frame
	local f = Ui.round(Ui.frame(gui, UDim2.fromOffset(300, 400), { BackgroundTransparency = 0, BackgroundColor3 = C.Panel, Name = name, Active = true }), 10)
	make("UIStroke", { Color = C.Line, Parent = f })
	Ui.pad(f, 10)
	return f
end

function Panel.arrange()
	if not pages.Log then
		return
	end
	local touch = UserInputService.PreferredInput == Enum.PreferredInput.Touch
	if touch ~= Ui.Touch then
		Ui.setTouch(touch)
	end
	local full = gui.AbsoluteSize
	local scale = touch and 1 or math.clamp(full.Y / 1000, 1, 2)
	scaler.Scale = scale
	local W, H = full.X / scale, full.Y / scale
	local kind = W < H * .9 and "Upright" or (W >= 1060 and H >= 560) and "Wide" or "Narrow"
	local wide = kind == "Wide"
	local shown = Panel.Open and not Panel.Minimised
	local rowH, g = touch and 44 or 32, 8
	pill.Show(not shown)
	pill.Set(touch and "Animation Tester" or "Animation Tester  [T]")
	dock.Visible, bar.Visible, side.Visible = shown, shown, shown and wide
	if not shown then
		Ui.hideTip()
	end
	if kind ~= layout then
		layout = kind
		sideScroll.Parent = wide and side or dockBody
		tabs.Visible = not wide
	end
	head.Size = UDim2.new(1, 0, 0, rowH)
	tabs.Position, tabs.Size = UDim2.fromOffset(0, rowH + 6), UDim2.new(1, 0, 0, rowH)
	local top = rowH + 6 + (wide and 0 or rowH + 6)
	dockBody.Position, dockBody.Size = UDim2.fromOffset(0, top), UDim2.new(1, 0, 1, -top)
	local body -- height of the page area in the dock
	if wide then
		local h = math.min(H - 2 * g, 860)
		dock.Position, dock.Size = UDim2.fromOffset(g, g), UDim2.fromOffset(290, h)
		side.Position, side.Size = UDim2.fromOffset(W - 290 - g, g), UDim2.fromOffset(290, h)
		bar.AnchorPoint, bar.Position, bar.Size = Vector2.new(.5, 1), UDim2.fromOffset(W / 2, H - g), UDim2.fromOffset(math.min(W - 2 * 290 - 4 * g, 720), 0)
		body = h - 20 - top
	elseif kind == "Narrow" then
		local w = math.clamp(W * .36, 250, 320)
		dock.Position, dock.Size = UDim2.fromOffset(g, g), UDim2.fromOffset(w, H - 2 * g)
		bar.AnchorPoint, bar.Position, bar.Size = Vector2.new(0, 1), UDim2.fromOffset(w + 2 * g, H - g), UDim2.fromOffset(W - w - 3 * g, 0)
		body = H - 2 * g - 20 - top
	else
		local h = math.floor(H * .42)
		dock.Position, dock.Size = UDim2.fromOffset(g, H - h - g), UDim2.fromOffset(W - 2 * g, h)
		bar.AnchorPoint, bar.Position, bar.Size = Vector2.new(0, 1), UDim2.fromOffset(g, H - h - 2 * g), UDim2.fromOffset(W - 2 * g, 0)
		body = h - 20 - top
	end
	-- one row if Play, Stop, the two frame steps, Loop and the speeds all fit at full size, else the speeds get a row of their own
	local inner = bar.Size.X.Offset - 24
	local keys = 64 + 3 * 44 + 56 + 5 * 5
	local own = keys + 5 * 48 + 4 * 5 > inner
	local speedW = own and math.min(math.floor((inner - 4 * 5) / 5), 96) or 48
	speedRow.AutomaticSize = own and Enum.AutomaticSize.Y or Enum.AutomaticSize.XY
	speedRow.Size = own and UDim2.fromScale(1, 0) or UDim2.fromOffset(0, 0)
	for _, b in speeds do
		b.Frame.Size = UDim2.fromOffset(math.max(speedW, 44), rowH)
	end
	pages.List.Visible = wide or tab == "List"
	sideScroll.Visible = wide or tab ~= "List"
	pages.View.Visible = wide or tab == "View"
	pages.Pack.Visible = wide and packHas or not wide and tab == "Pack"
	pages.Log.Visible = wide or tab == "Log"
	pages.Log.Size = UDim2.new(1, 0, 0, wide and 240 or math.max(body - 4, 110))
	for name, b in tabButtons do
		b.Active(name == tab)
	end
	-- the camera puts the dummies into the part of the screen that stays free
	local s = { Left = 0, Right = 0, Top = GuiService:GetGuiInset().Y, Bottom = 0 }
	if shown then
		local barH = bar.AbsoluteSize.Y + g * scale
		if wide then
			s.Left, s.Right, s.Bottom = (290 + g) * scale, (290 + g) * scale, barH
		elseif kind == "Narrow" then
			s.Left, s.Bottom = dock.Size.X.Offset * scale + g, barH
		else
			s.Bottom = dock.Size.Y.Offset * scale + barH + g
		end
	end
	View.Space = s
end

local core = {}
local function hideCore(on: boolean) -- chat and player list would lie on top of the docks
	for _, t in { Enum.CoreGuiType.Chat, Enum.CoreGuiType.PlayerList } do
		if on then
			if core[t] == nil then
				core[t] = StarterGui:GetCoreGuiEnabled(t)
			end
			StarterGui:SetCoreGuiEnabled(t, false)
		elseif core[t] ~= nil then
			StarterGui:SetCoreGuiEnabled(t, core[t])
			core[t] = nil
		end
	end
end

function Panel.open(on: boolean)
	local was = Panel.Open
	Panel.Open, Panel.Minimised = on, false
	hideCore(on)
	Panel.arrange()
	if was ~= on then
		Panel.Toggled:Fire(on)
	end
end

function Panel.minimise(on: boolean)
	Panel.Minimised = on
	hideCore(Panel.Open and not on)
	Panel.arrange()
end

function Panel.build(owner)
	app = owner
	gui = make("ScreenGui", { Name = "AnimTester", ResetOnSpawn = false, ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets, DisplayOrder = 500, ZIndexBehavior = Enum.ZIndexBehavior.Sibling })
	scaler = make("UIScale", { Parent = gui })
	pill = Ui.button(gui, { Text = "Animation Tester", Width = 184, Strong = true, On = function()
		if Panel.Open then
			Panel.minimise(false)
		else
			Panel.open(true)
		end
	end })
	pill.Frame.AnchorPoint, pill.Frame.Position = Vector2.new(.5, 0), UDim2.new(.5, 0, 0, 8)
	make("UIStroke", { Color = C.Line, ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Parent = pill.Frame })

	dock = shell("Dock")
	head = Ui.frame(dock, UDim2.new(1, 0, 0, 32), { Name = "Head" })
	Ui.text(head, "Animation Tester", { Strong = true, TextSize = 17, Size = UDim2.new(1, -96, 1, 0) })
	for i, b in { { "Close", "Danger", function()
		Panel.open(false)
	end }, { "Minimise", "Plain", function()
		Panel.minimise(true)
	end } } do
		local w = Ui.button(head, { Icon = b[1], Kind = b[2], Width = 42, Name = b[1], On = b[3] })
		w.Frame.AnchorPoint, w.Frame.Position = Vector2.new(1, 0), UDim2.new(1, (i - 1) * -48, 0, 0)
	end
	tabs = Ui.frame(dock, UDim2.new(1, 0, 0, 32), { Name = "Tabs", Visible = false })
	Ui.list(tabs, 4, true, { HorizontalFlex = Enum.UIFlexAlignment.Fill })
	for i, name in { "List", "View", "Pack", "Log" } do
		tabButtons[name] = Ui.button(tabs, { Text = name, Width = 10, Order = i, TextSize = 14, On = function()
			tab = name
			Panel.arrange()
		end })
	end
	dockBody = Ui.frame(dock, UDim2.fromScale(1, 1), { Name = "Body" })
	side = shell("Side")
	sideScroll = Ui.scroll(side, UDim2.fromScale(1, 1), { Name = "Pages" })
	Ui.list(sideScroll, 10)
	pages.List = buildList(dockBody)
	pages.View = buildView(sideScroll)
	pages.Pack = auto(sideScroll, "Pack", 2)
	pages.PackEmpty = Ui.note(pages.Pack, "This pack has no extra controls.")
	buildBar(gui)
	pages.Log = buildLog(sideScroll)

	Panel.refreshList()
	Panel.refreshBar()
	Library.Changed:Connect(Panel.refreshList)
	Playback.Changed:Connect(Panel.refreshBar)
	Playback.Marker:Connect(function(dummy, name, value, time, anim)
		local fps = anim.Info[dummy.Rig].FPS
		Panel.log(("%6.3f s  f%-3d %s%s  %s"):format(time, math.round(time * fps), name, value ~= "" and "=" .. value or "", dummy.IsMe and "Me" or dummy.Rig), C.Gold)
	end)
	gui:GetPropertyChangedSignal("AbsoluteSize"):Connect(Panel.arrange)
	UserInputService:GetPropertyChangedSignal("PreferredInput"):Connect(Panel.arrange)
	bar:GetPropertyChangedSignal("AbsoluteSize"):Connect(function()
		task.defer(Panel.arrange)
	end)
	RunService.PreRender:Connect(function()
		if Panel.Open and not Panel.Minimised then
			frameUpdate()
		end
	end)
	gui.Parent = Players.LocalPlayer:WaitForChild("PlayerGui")
	Panel.Gui = gui
	Panel.arrange()
end

-- marks the selected row and opens the folders around it
function Panel.picked(anim)
	local key = anim.Pack .. "/" .. anim.Group
	if folded[anim.Pack] or folded[key] or not listRows[anim.Path] then
		folded[anim.Pack], folded[key] = false, false
		Panel.refreshList()
	end
	for path, b in listRows do
		b.Active(path == anim.Path)
	end
	Panel.refreshBar()
end

return Panel
