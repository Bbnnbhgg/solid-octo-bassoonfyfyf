--[[ Effects: builds and plays the layered effects (clients only).
  - An effect is one container Part (invisible, anchored) with ParticleEmitters under it, plus lights, rock chips and a crater: the
    way VFX Studio saves its effects. Every emitter has the attributes EmitCount, EmitDelay, EmitDuration and Priority.
  - Where it comes from: ReplicatedStorage.AnimForge.VFX.<Name> (your own, made or changed with VFX Studio) first, else the recipe
    of that name in Recipes.luau, in the colours of the event's theme.
  - Everything is pooled when a bundle loads (Preload); a play only moves it, colours it and lets it emit.
  - Pictures: Roblox's own particle pictures, so nothing has to be uploaded. Your own go into ReplicatedStorage.AnimForge.Pictures
    (a ModuleScript returning { impact = { id = "rbxassetid://...", grid = "Grid4x4" } }): layers that need one then play too.
]]
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local Chunks = require(script.Parent.Chunks)
local Recipes = require(script.Parent.Recipes)

local Effects = {}

Effects.TEXTURES = {
	glow = { id = "rbxasset://textures/particles/explosion01_implosion_main.dds" },
	star = { id = "rbxasset://textures/particles/sparkles_main.dds" },
	ring = { id = "rbxasset://textures/particles/forcefield_vortex_main.dds" },
	wave = { id = "rbxasset://textures/particles/explosion01_shockwave_main.dds" },
	smoke = { id = "rbxasset://textures/particles/smoke_main.dds" },
	fire = { id = "rbxasset://textures/particles/explosion01_core_main.dds" },
	square = { id = "rbxasset://textures/particles/SquareParticle.png" },
}
Effects.POOL = 3
Effects.TimeScale = 1 -- below 1: every effect in slow motion (for a look at it, or for a slow-motion moment)

local pools = {} -- [name .. theme] = { items = {}, next = 0 }
local contents = setmetatable({}, { __mode = "k" }) -- [item] = { { object, layer or nil } }
local authored = setmetatable({}, { __mode = "k" }) -- [object] = its values as made
local running = setmetatable({}, { __mode = "k" }) -- [stream] = play counter
local streams = setmetatable({}, { __mode = "k" }) -- [part] = { [event id] = { attachments and emitters } }
local ownPictures = nil
local warned = {}
local folder = nil

function Effects.warnOnce(key, message)
	if not warned[key] then
		warned[key] = true
		warn("[AnimForge] " .. message)
	end
end

function Effects.stage()
	if not folder or not folder.Parent then
		folder = Instance.new("Folder")
		folder.Name = "AnimForgeVFX"
		folder.Parent = workspace
	end
	return folder
end

function Effects.after(seconds, fn)
	task.delay(seconds / math.max(Effects.TimeScale, 0.01), fn)
end

------------------------------------------------------------------------------------------------ pictures and colours
function Effects.picture(name)
	if ownPictures == nil then
		ownPictures = {}
		local root = ReplicatedStorage:FindFirstChild("AnimForge")
		local module = root and root:FindFirstChild("Pictures")
		if module and module:IsA("ModuleScript") then
			local ok, result = pcall(require, module)
			if ok and type(result) == "table" then
				ownPictures = result
			end
		end
	end
	local own = ownPictures[name]
	if type(own) == "table" and type(own.id) == "string" and own.id ~= "" then
		return own
	end
	return Effects.TEXTURES[name]
end

function Effects.theme(name)
	return Recipes.Themes[name or "white"] or Recipes.Themes.white
end

local function rgb(c)
	return Color3.fromRGB(c[1], c[2], c[3])
end

local GROUND = Color3.fromRGB(196, 188, 176)

-- one colour of a layer: a role of the theme, the ground's own colour, or { r, g, b }
function Effects.colour(role, theme, ground)
	if type(role) == "table" then
		return rgb(role)
	end
	if role == "ground" then
		return ground or GROUND
	end
	if role == "hot" then -- between the bright middle and the colour itself
		return rgb(theme.core):Lerp(rgb(theme.main), 0.55)
	end
	if role == "mid" and not theme.mid then -- between the colour and its dark end
		return rgb(theme.main):Lerp(rgb(theme.deep), 0.45)
	end
	return rgb(theme[role] or theme.main)
end

local function colours(list, theme, ground)
	local n = #list
	if n == 1 then
		return ColorSequence.new(Effects.colour(list[1], theme, ground))
	end
	local points = {}
	for i, role in list do
		table.insert(points, ColorSequenceKeypoint.new((i - 1) / (n - 1), Effects.colour(role, theme, ground)))
	end
	return ColorSequence.new(points)
end

local function numbers(list, scale)
	local points = {}
	for _, k in list do
		table.insert(points, NumberSequenceKeypoint.new(k[1], k[2] * (scale or 1)))
	end
	return NumberSequence.new(points)
end

local function range(v, default)
	v = v or default
	return NumberRange.new(v[1], v[2])
end

------------------------------------------------------------------------------------------------ building from a recipe
local FACE = {
	camera = Enum.ParticleOrientation.FacingCamera,
	along = Enum.ParticleOrientation.VelocityParallel,
	flat = Enum.ParticleOrientation.VelocityPerpendicular,
}

function Effects.emitter(layer, theme)
	local picture = Effects.picture(layer.tex)
	if not picture or (layer.needs and not Effects.picture(layer.needs)) or (layer.unless and Effects.picture(layer.unless)) then
		return nil
	end
	local e = Instance.new("ParticleEmitter")
	e.Name = layer.name
	e.Texture = picture.id
	if picture.grid then
		e.FlipbookLayout = Enum.ParticleFlipbookLayout[picture.grid]
		e.FlipbookMode = Enum.ParticleFlipbookMode.OneShot
	end
	e.Lifetime = range(layer.life)
	e.Size = numbers(layer.size)
	e.Transparency = numbers(layer.fade)
	e.Color = colours(layer.col, theme)
	e.Speed = range(layer.speed, { 0, 0 })
	local spread = layer.spread or 0
	e.SpreadAngle = Vector2.new(spread, spread)
	e.EmissionDirection = Enum.NormalId.Top
	e.Drag = layer.drag or 0
	local a = layer.acc or { 0, 0, 0 }
	e.Acceleration = Vector3.new(a[1], a[2], a[3])
	e.Rotation = range(layer.rot, { 0, 0 })
	e.RotSpeed = range(layer.spin, { 0, 0 })
	e.Orientation = FACE[layer.face or "camera"]
	local squash = layer.squash or 0
	if layer.face == "along" then
		squash = -squash -- (seen in Studio: VelocityParallel lays the picture's width along the flight, so long and thin is a squash below 0)
	end
	e.Squash = NumberSequence.new(squash)
	e.LightEmission = layer.add or 1
	e.LightInfluence = layer.lit or 0
	e.Brightness = layer.bright or 1
	e.ZOffset = layer.z or 0
	e.LockedToPart = layer.lock == 1
	e.Rate = layer.rate or 0
	e.Enabled = false
	if layer.ring then -- starts on a circle and flies outward (or, inward = 1, stays inside it and flies up)
		e.Shape = Enum.ParticleEmitterShape.Cylinder
		e.ShapeStyle = Enum.ParticleEmitterShapeStyle.Volume
		e.ShapeInOut = Enum.ParticleEmitterShapeInOut.Outward
		if layer.sphere then
			e.Shape = Enum.ParticleEmitterShape.Sphere
			e.ShapeStyle = Enum.ParticleEmitterShapeStyle.Surface
		end
	elseif layer.box then
		e.Shape = Enum.ParticleEmitterShape.Box
		e.ShapeStyle = Enum.ParticleEmitterShapeStyle.Volume
	end
	e:SetAttribute("EmitCount", layer.n or 1)
	e:SetAttribute("EmitDelay", layer.delay or 0)
	e:SetAttribute("EmitDuration", layer.dur or 0)
	e:SetAttribute("Priority", layer.prio or 1)
	return e
end

local function holder(name, size, parent)
	local p = Instance.new("Part")
	p.Name = name
	p.Size = size
	p.Transparency = 1
	p.Anchored, p.CanCollide, p.CanQuery, p.CanTouch, p.CastShadow, p.Massless = true, false, false, false, false, true
	p.Parent = parent
	return p
end

-- the container of a recipe: emitters straight in it; a layer that starts on a circle or in a box sits in a Part of that size
function Effects.build(name, themeName)
	local recipe = Recipes.Effects[name]
	if not recipe then
		return nil
	end
	local theme = Effects.theme(themeName)
	local item = holder(name, Vector3.new(0.05, 0.05, 0.05), nil)
	for _, layer in recipe do
		if layer.light then
			local light = Instance.new("PointLight")
			light.Name = layer.name
			light.Color = Effects.colour("main", theme)
			light.Range = layer.range
			light.Brightness = 0
			light.Shadows = false
			light:SetAttribute("Peak", layer.light)
			light:SetAttribute("EmitDuration", layer.dur)
			light:SetAttribute("Priority", layer.prio or 1)
			light.Parent = item
		elseif layer.tex then
			local e = Effects.emitter(layer, theme)
			if e and (layer.ring or layer.box) then
				local size = layer.box or { layer.ring * 2, layer.sphere and layer.ring * 2 or 0.2, layer.ring * 2 }
				if layer.ring and layer.inward ~= 1 and not layer.sphere then -- a flat layer of dust: thrown out sideways by the ring of a cylinder
					e.EmissionDirection = Enum.NormalId.Right
					e.SpreadAngle = Vector2.new(0, 180)
				end
				e.Parent = holder("Around", Vector3.new(size[1], size[2], size[3]), item)
			elseif e then
				e.Parent = item
			end
		end
	end
	return item
end

------------------------------------------------------------------------------------------------ pools
local function source(name, themeName)
	local root = ReplicatedStorage:FindFirstChild("AnimForge")
	local library = root and root:FindFirstChild("VFX")
	local found = library and (library:FindFirstChild(name .. "_" .. tostring(themeName)) or library:FindFirstChild(name))
	if found then
		if found:IsA("Attachment") or found:IsA("BasePart") or found:IsA("Model") then
			return found:Clone(), false
		end
		Effects.warnOnce("vfxkind:" .. name, "VFX effect '" .. name .. "' must be an Attachment, a Part or a Model (a VFX Studio container)")
	end
	return Effects.build(name, themeName), true
end

local function adopt(item)
	local list = item:GetDescendants()
	table.insert(list, item)
	for _, d in list do
		if d:IsA("ParticleEmitter") then
			authored[d] = { Size = d.Size, Speed = d.Speed, Color = d.Color, Rate = d.Rate, Acceleration = d.Acceleration }
			d.Enabled = false
		elseif d:IsA("Light") then
			authored[d] = { Brightness = d:GetAttribute("Peak") or d.Brightness, Range = d.Range }
			d.Brightness = 0
		elseif d:IsA("Beam") or d:IsA("Trail") then
			d.Enabled = false
		elseif d:IsA("BasePart") then
			d.Anchored, d.CanCollide, d.CanQuery, d.CanTouch = true, false, false, false
		end
	end
	contents[item] = list
	if item:IsA("Attachment") then
		item.Parent = workspace.Terrain
	else
		item.Parent = Effects.stage()
	end
end

-- the pool of an effect in a theme (made on first call: call it from Preload)
function Effects.prepare(name, themeName)
	local key = name .. "/" .. tostring(themeName or "white")
	local pool = pools[key]
	if pool and pool.items[1] and pool.items[1].Parent then
		return pool
	end
	pool = { items = {}, next = 0, ground = {}, solids = {}, used = {} }
	for i = 1, Effects.POOL do
		local item, built = source(name, themeName)
		if not item then
			Effects.warnOnce("vfx:" .. tostring(name), "no VFX effect '" .. tostring(name) .. "' in Recipes or in ReplicatedStorage.AnimForge.VFX")
			return nil
		end
		adopt(item)
		pool.items[i] = item
		pool.built = built
	end
	if pool.built then
		for _, layer in Recipes.Effects[name] do
			if layer.col and table.find(layer.col, "ground") then
				pool.ground[layer.name] = layer.col
			elseif layer.chunks or layer.crater then
				Chunks.prepare(layer)
				table.insert(pool.solids, layer)
			end
		end
	end
	pools[key] = pool
	return pool
end

------------------------------------------------------------------------------------------------ playing
local function scaled(sequence, s)
	if s == 1 then
		return sequence
	end
	local points = {}
	for _, k in sequence.Keypoints do
		table.insert(points, NumberSequenceKeypoint.new(k.Time, k.Value * s, k.Envelope * s))
	end
	return NumberSequence.new(points)
end

local function fire(d, s, tier)
	local priority = d:GetAttribute("Priority") or 1
	if priority > tier.priority then
		return
	end
	local delay = tonumber(d:GetAttribute("EmitDelay")) or 0
	local duration = tonumber(d:GetAttribute("EmitDuration")) or 0
	local made = authored[d]
	local go
	if d:IsA("ParticleEmitter") then
		d.TimeScale = Effects.TimeScale
		if made then
			d.Size = scaled(made.Size, s)
			d.Speed = NumberRange.new(made.Speed.Min * s, made.Speed.Max * s)
			d.Rate = made.Rate * tier.count
		end
		go = function()
			if duration > 0 then
				d.Enabled = true
				Effects.after(duration, function()
					d.Enabled = false
				end)
			end
			local count = tonumber(d:GetAttribute("EmitCount")) or tonumber(d:GetAttribute("Count")) or 1
			if count > 0 and not (duration > 0 and d.Rate > 0) then
				d:Emit(math.max(1, math.round(count * tier.count)))
			end
		end
	elseif d:IsA("Beam") or d:IsA("Trail") then
		go = function()
			d.Enabled = true
			Effects.after(duration > 0 and duration or 0.15, function()
				d.Enabled = false
			end)
		end
	elseif d:IsA("Light") then
		go = function()
			d.Range = math.min((made and made.Range or 12) * s, 60)
			d.Brightness = (made and made.Brightness or 4) * math.min(s, 1.6)
			local seconds = (duration > 0 and duration or 0.1) / math.max(Effects.TimeScale, 0.01)
			TweenService:Create(d, TweenInfo.new(seconds, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { Brightness = 0 }):Play()
		end
	end
	if go then
		if delay > 0 then
			Effects.after(delay, go)
		else
			go()
		end
	end
end

-- one burst of an effect at a CFrame (its up axis = the way it goes). opts: strength (sizes, speeds, light), tier (VFXProvider),
-- theme, follow (a part to stay on), ground (what Chunks.ground found: colour, material, normal)
function Effects.burst(name, cframe, opts)
	local pool = Effects.prepare(name, opts.theme)
	if not pool then
		return nil
	end
	local s = math.clamp(tonumber(opts.strength) or 1, 0.3, 3)
	pool.next = pool.next % #pool.items + 1
	local item = pool.items[pool.next]
	if item:IsA("Model") then
		item:PivotTo(cframe)
	else
		item.CFrame = cframe -- (an Attachment under Terrain: world space)
	end
	local tier = opts.tier
	for _, d in contents[item] do
		if d ~= item and d:IsA("BasePart") and pool.built then
			d.CFrame = cframe
		end
		if d:IsA("ParticleEmitter") and pool.ground[d.Name] then
			local dust = (opts.ground and opts.ground.Color or GROUND):Lerp(Color3.fromRGB(236, 228, 214), 0.6)
			d.Color = ColorSequence.new(dust)
		end
		fire(d, s, tier)
	end
	if opts.follow and not item:IsA("Model") then -- it stays on the part (its layers with lock = 1 go with it)
		local part, offset, ends = opts.follow, opts.follow.CFrame:ToObjectSpace(cframe), os.clock() + 0.6 / math.max(Effects.TimeScale, 0.01)
		local link = nil
		link = RunService.PreRender:Connect(function()
			if os.clock() > ends or not part.Parent or pool.used[item] ~= ends then
				link:Disconnect()
			else
				item.CFrame = part.CFrame * offset
			end
		end)
		pool.used[item] = ends
	else
		pool.used[item] = nil
	end
	for _, layer in pool.solids do
		if (layer.prio or 1) <= tier.priority then
			Chunks.play(layer, cframe, s, opts.ground, tier.count, Effects.TimeScale)
		end
	end
	return item
end

------------------------------------------------------------------------------------------------ streams on a part (an aura along a blade)
-- emitters of a recipe spread along base -> tip of a weapon part; made once per part and event
function Effects.stream(part, event, name)
	local recipe = Recipes.Effects[name or event.effect]
	if not part or not recipe then
		return nil
	end
	local byId = streams[part]
	if not byId then
		byId = {}
		streams[part] = byId
	end
	local got = byId[event.id]
	if got and got[1] and got[1].Parent then
		return got
	end
	got = {}
	local b, t = event.base or { 0, 0, 0 }, event.tip or { 0, 0, 0 }
	local base, tip = Vector3.new(b[1], b[2], b[3]), Vector3.new(t[1], t[2], t[3])
	local spots = math.clamp(math.ceil((tip - base).Magnitude / 0.9), 2, 5)
	for i = 1, spots do
		local a = Instance.new("Attachment")
		a.Name = "AnimForgeAura" .. i
		a.Position = base:Lerp(tip, (i - 0.5) / spots)
		a.Parent = part
		table.insert(got, a)
		for _, layer in recipe do
			local e = layer.tex and Effects.emitter(layer, Effects.theme(event.theme))
			if e then
				e.Rate = e.Rate / spots
				authored[e] = { Rate = e.Rate }
				e.Parent = a
				table.insert(got, e)
			end
		end
	end
	byId[event.id] = got
	return got
end

function Effects.startStream(part, event, tier, name)
	local got = Effects.stream(part, event, name)
	if not got then
		return nil
	end
	for _, e in got do
		if e:IsA("ParticleEmitter") and (e:GetAttribute("Priority") or 1) <= tier.priority then
			e.TimeScale = Effects.TimeScale
			e.Rate = authored[e].Rate * tier.count
			e.Enabled = true
		end
	end
	local token = (running[got] or 0) + 1
	running[got] = token
	-- the spots jump along the weapon every frame, so the stream comes out of all of it and not out of a few points
	local b, t = event.base or { 0, 0, 0 }, event.tip or { 0, 0, 0 }
	local base, tip, spots = Vector3.new(b[1], b[2], b[3]), Vector3.new(t[1], t[2], t[3]), {}
	for _, a in got do
		if a:IsA("Attachment") then
			table.insert(spots, a)
		end
	end
	local link = RunService.PreRender:Connect(function()
		for i, a in spots do
			a.Position = base:Lerp(tip, (i - math.random()) / #spots)
		end
	end)
	return function()
		Effects.after(tonumber(event.tail) or 0, function()
			link:Disconnect()
			if running[got] ~= token then
				return -- a newer play of it is on
			end
			for _, e in got do
				if e:IsA("ParticleEmitter") then
					e.Enabled = false
				end
			end
		end)
	end
end

return Effects
