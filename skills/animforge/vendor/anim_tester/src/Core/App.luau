-- Ties list, playback, stage and panel together, and gives the packs' extensions their API (see API.md).
local UserInputService = game:GetService("UserInputService")

local Library = require(script.Parent.Library)
local Panel = require(script.Parent.Panel)
local Playback = require(script.Parent.Playback)
local Stage = require(script.Parent.Stage)
local Ui = require(script.Parent.Ui)
local Util = require(script.Parent.Util)
local View = require(script.Parent.View)

local root = script.Parent.Parent
local App = { Selected = nil :: any, Mode = "Both", OnSelect = Util.signal(), OnPack = Util.signal() }

local pack: string? = nil -- whose controls are on
local sequences: { any } = {}

------------------------------------------------------------------------------------------------ what the buttons do
-- whatever runs on its own ends before something else is started by hand
local function quiet()
	for _, s in sequences do
		s.Stop()
	end
	sequences = {}
	Playback.stopAll(0)
end

local function enter(name: string?)
	if name ~= pack then
		local old = pack
		pack = name
		Panel.showPack(name)
		App.OnPack:Fire(old, name)
	end
end

function App.Play()
	local anim = App.Selected
	if not anim then
		return
	end
	if #Stage.Dummies == 0 then
		Stage.show(App.Mode)
	end
	quiet()
	Playback.setPaused(false)
	if not Playback.start(Stage.Dummies, anim) then
		Panel.log(anim.Name .. " has no version for this rig", Ui.C.Text)
	end
end

function App.Toggle()
	local p = Playback.Main
	if p and not p.Finished then
		Playback.setPaused(not Playback.Paused)
	else
		App.Play()
	end
end

function App.Stop()
	quiet()
	Playback.setPaused(false)
end

-- makes sure there is something to look at, held still
local function still()
	if not Playback.Main and App.Selected then
		Playback.setPaused(true)
		Playback.start(Stage.Dummies, App.Selected)
	end
	return Playback.Main
end

function App.Step(n: number)
	if still() then
		Playback.step(n)
	end
end

function App.Scrub(a: number)
	local p = still()
	if p then
		Playback.seek(p, math.min(a * p.Length, p.Length - 1e-3))
	end
end

function App.Looping(): boolean
	if Playback.Loop ~= nil then
		return Playback.Loop
	end
	local a = Playback.Main and Playback.Main.Anim or App.Selected
	return a ~= nil and a.Loop
end

function App.Select(anim, play: boolean?)
	App.Selected = anim
	enter(anim.Pack)
	Panel.picked(anim)
	if play then
		App.Play()
	end
	App.OnSelect:Fire(anim)
end

-- R6, R15, Both, Me, None. What was playing goes on with the new dummies
function App.Show(mode: string)
	local p = Playback.Main
	local anim, time = p and p.Anim, p and p.Time or 0
	if mode ~= "None" then
		App.Mode = mode
	end
	Stage.show(mode)
	if anim and mode ~= "None" then
		Playback.start(Stage.Dummies, anim, { StartAt = time })
	end
end

------------------------------------------------------------------------------------------------ extension API
local remotes
local function remote(class: string): any
	remotes = remotes or root:WaitForChild("Remotes", 10)
	return remotes and remotes:WaitForChild(class, 10)
end
local heard: { [string]: { any } } = {}
local listening = false

local function list(who): { any }
	if who == nil then
		return Stage.Dummies
	elseif who.Model then
		return { who }
	end
	return who
end

local function find(anim, name: string?): any
	if type(anim) == "string" then
		local a = Library.find(anim, name or pack)
		if not a then
			warn("[AnimTester] no animation called " .. anim)
		end
		return a
	end
	return anim
end

-- a playback the way extensions see it
local function wrap(p)
	if not p then
		return nil
	end
	local tracks = {}
	for _, item in p.Items do
		table.insert(tracks, item.Track)
	end
	return {
		Tracks = tracks, Anim = p.Anim,
		Stop = function(fade)
			Playback.stop(p, type(fade) == "number" and fade or 0)
		end,
		OnMarker = function(fn)
			return p.Marked:Connect(fn)
		end,
		OnEnd = function(fn)
			return p.Ended:Connect(fn)
		end,
	}
end

local function newApi(name: string)
	local api = {}
	local n = 0
	local function add(make, ...)
		local c = make(Panel.area(name), ...)
		n += 1
		c.Frame.LayoutOrder = n -- in the order they are made
		return c
	end
	local function tip(c, opts)
		if type(opts) == "table" and type(opts.Tip) == "string" then
			Ui.tip(c.Frame, opts.Tip)
		end
		return c
	end
	function api.Section(title)
		return add(Ui.section, title)
	end
	function api.Button(text, fn, opts)
		return tip(add(Ui.button, { Text = text, On = fn }), opts)
	end
	function api.Toggle(text, on, fn, opts)
		return tip(add(Ui.toggle, text, on, fn), opts)
	end
	function api.Choice(text, options, value, fn, opts)
		return tip(add(Ui.choice, text, options, value, fn), opts)
	end
	function api.Slider(text, range, fn, opts)
		return tip(add(Ui.slider, text, range, fn), opts)
	end
	function api.Note(text)
		return add(Ui.note, text)
	end

	api.Open, api.Minimise = Panel.open, Panel.minimise
	function api.Log(text)
		Panel.log(tostring(text), Ui.C.Text)
	end

	function api.Anims(which)
		local out = {}
		for _, p in Library.Packs do
			if which == nil or p.Name == which then
				for _, a in p.Anims do
					table.insert(out, a)
				end
			end
		end
		return out
	end
	function api.Find(path)
		return Library.find(path, name)
	end
	function api.Selected()
		return App.Selected
	end
	function api.Select(anim)
		local a = find(anim, name)
		if a then
			App.Select(a, false)
		end
	end
	function api.OnSelect(fn)
		return App.OnSelect:Connect(fn)
	end

	function api.Dummies()
		return table.clone(Stage.Dummies)
	end
	function api.OnDummies(fn)
		return Stage.Changed:Connect(fn)
	end
	api.Show = App.Show
	api.Spawn, api.Me, api.Clear, api.Spot = Stage.spawn, Stage.me, Stage.clear, Stage.spot
	function api.Pair(rigA, rigB, opts)
		opts = opts or {}
		local offset = opts.Offset or CFrame.new(0, 0, -(opts.Distance or 5)) * CFrame.Angles(0, math.pi, 0)
		local a = Stage.spawn(rigA, Stage.spot(0, 0))
		local mid = offset.Position / 2 -- the middle of the pair stands where the dummies stand
		Stage.place(a, a.Root.CFrame * CFrame.new(-mid.X, 0, -mid.Z))
		local b = Stage.spawn(rigB, a.Root.CFrame * offset)
		if opts.Offset then
			b.Root.CFrame = a.Root.CFrame * offset
		end
		return a, b
	end

	function api.Play(who, anim, opts)
		local a = find(anim, name)
		return a and wrap(Playback.start(list(who), a, opts))
	end
	function api.Stop(who)
		if who == nil then
			App.Stop()
		else
			for _, d in list(who) do
				Playback.stopOn(d, 0)
			end
		end
	end
	function api.Sequence(entries, opts)
		local out = {}
		for i, e in entries do
			local copy = table.clone(e)
			copy.Anim, copy.Who = find(e.Anim, name), list(e.Who)
			if not copy.Anim then
				return { Stop = function() end, OnEnd = function() end }
			end
			out[i] = copy
		end
		local s = Playback.sequence(out, opts)
		table.insert(sequences, s)
		return s
	end
	function api.OnMarker(fn)
		return Playback.Marker:Connect(fn)
	end

	function api.Equip(who, prop, on)
		if who == nil then
			Stage.equipAll(prop, on ~= false)
			local first = Stage.Dummies[1]
			return first and first.Held[prop] and first.Held[prop].Model
		end
		local model
		for _, d in list(who) do
			if on == false then
				Stage.unequip(d, prop)
			else
				model = Stage.equip(d, prop) or model
			end
		end
		return model
	end
	function api.Held(dummy, prop)
		return dummy.Held[prop] and dummy.Held[prop].Model
	end

	api.Clock = Playback.clock
	function api.After(seconds, fn)
		return Playback.at(Playback.clock() + seconds, fn)
	end
	function api.Speed()
		return Playback.Speed
	end
	function api.Paused()
		return Playback.Paused
	end

	api.Folder = Util.make("Folder", { Name = name, Parent = Stage.folder() })
	local entered, left = Util.signal(), Util.signal()
	function api.OnEnter(fn)
		return entered:Connect(fn)
	end
	function api.OnLeave(fn)
		return left:Connect(fn)
	end
	App.OnPack:Connect(function(old, new)
		if old == name then
			left:Fire()
		elseif new == name then
			entered:Fire()
		end
	end)

	function api.Fire(what, ...)
		remote("Event"):FireServer(what, ...)
	end
	function api.Invoke(what, ...)
		return remote("Function"):InvokeServer(what, ...)
	end
	function api.On(what, fn)
		heard[what] = heard[what] or {}
		table.insert(heard[what], fn)
		if not listening then
			listening = true
			remote("Event").OnClientEvent:Connect(function(which, ...)
				for _, f in heard[which] or {} do
					task.spawn(f, ...)
				end
			end)
		end
	end
	return api
end

------------------------------------------------------------------------------------------------ start
function App.start()
	Library.scan()
	Panel.build(App)

	-- T opens and closes, but not while somebody types
	local context = Util.make("InputContext", { Name = "AnimTesterInput" }, {
		Util.make("InputAction", { Name = "Toggle", Type = Enum.InputActionType.Bool }, { Util.make("InputBinding", { KeyCode = Enum.KeyCode.T }) }),
	})
	context.Toggle.Pressed:Connect(function()
		if UserInputService:GetFocusedTextBox() then
			return
		elseif Panel.Open and Panel.Minimised then
			Panel.minimise(false)
		else
			Panel.open(not Panel.Open)
		end
	end)
	context.Parent = Panel.Gui

	for _, module in root:WaitForChild("Extensions"):GetChildren() do
		if module:IsA("ModuleScript") then
			task.spawn(function()
				local ok, result = pcall(require, module)
				local def = type(result) == "function" and { Init = result } or result
				if ok and type(def) == "table" and def.Init then
					ok, result = xpcall(def.Init, debug.traceback, newApi(def.Pack or module.Name))
				end
				if not ok then
					warn(("[AnimTester] extension %s: %s"):format(module.Name, tostring(result)))
					Panel.log(("Extension %s has an error, see Output"):format(module.Name), Ui.C.Text)
				end
			end)
		end
	end

	local camera = "Front" -- the first time the dummies are shown from the front; later the camera that was on when the panel closed
	Panel.Toggled:Connect(function(open)
		if open then
			Stage.show(App.Mode)
			if App.Selected then
				enter(App.Selected.Pack)
			end
			View.set(camera)
		else
			camera = View.Mode
			App.Stop()
			enter(nil)
			View.set("Free")
			Stage.clear()
			Stage.show("None")
			Stage.Origin = nil -- next time in front of you again
		end
	end)
	-- a rebuilt stage ends what ran on the old dummies
	Stage.Changed:Connect(function(_, moved)
		if not moved then
			for _, s in sequences do
				s.Stop()
			end
			sequences = {}
		end
	end)
end

return App
