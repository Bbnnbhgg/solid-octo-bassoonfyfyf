--[[ Ribbons: the streak a swing leaves (clients only). The curve comes ready with the move (`path`, made by animforge/bundle/swing.py: a smooth line
  through all poses of the swing, in the axes of the HumanoidRootPart), so it has no corners and grows evenly however few frames the swing has.
  The head of the streak runs along it just behind the blade; curved Beams are laid through FLAT or LINE places between its tail and its head, new every frame.

  A style (Recipes.Ribbons) is a stack of bands: a glow, a crescent that is thick in the middle and pointed at both ends, strands inside it, a sharp
  bright edge, thin lines, a gust that drifts outward. Every band has its own length and life, so they follow each other: the body goes first,
  the edge and the gust stay longest.
  Roblox sorts every beam by itself, by the distance of its middle: where one covering band lies on another, single pieces come out in the wrong order and
  the streak gets stripes like piano keys. A large ZOffset is no way out: it moves every piece its own way, and thin lines open between them (both seen in
  Studio). So covering bands never lie on each other, the body ends where the hot band begins (`under`), and what lies on the body has the same middle (`on`,
  or a fist's bands): then a tiny ZOffset is enough. Such bands are cut at the same places: no `lag`, no `a`.
  Small shards fly off where the head passes (`bits`, a recipe).

  An event with a style and no `path` (made by hand) follows the weapon itself. A `trail` event without a style is one plain Trail.
]]
local RunService = game:GetService("RunService")

local Effects = require(script.Parent.Effects)
local Parts = require(script.Parent.Parts)
local Recipes = require(script.Parent.Recipes)

local Ribbons = {}

local FLAT, LINE = 12, 8 -- places along a band that lies flat (its edges bend), and along a line that faces the camera
local LAP, POINT = 0.012, 0.06 -- how far a band reaches under the one it ends at, so that no gap shows, and how much more toward the points (parts of the blade)
local OVER = 0.15 -- how far the pieces of a line reach over each other (part of its width)
local THROW = 3 -- places that let shards go, spread over what the head passed in this frame
local CROWD = 3 -- streaks at the same moment before the next ones get fewer bands
local RAMP = 0.05 -- seconds a streak needs to come up from faint to full
local EVERY, STEP, MOST = 1 / 30, 0.35, 24 -- following a weapon: seconds and studs between two places, and how many are kept
-- how a band looks across: a picture that ships with Roblox, laid along the streak. row: one row of it all along; else from v = 0.2 to 0.8 of it
local LOOKS = {
	inner = { id = "rbxasset://textures/particles/smoke_color.dds", row = 0.5 }, -- rises slowly from the inside, sharp on the outside
	soft = { id = "rbxasset://textures/particles/explosion01_implosion_main.dds", row = 0.5 },
	solid = { id = "rbxasset://textures/ui/Input/Disk_padded.png", row = 0.5 }, -- the same everywhere, with two clean edges
	body = { id = "rbxasset://textures/particles/smoke_main.dds" },
	strands = { id = "rbxasset://textures/particles/fire_main.dds", tint = Color3.new(0.64, 0.82, 1) }, -- (that picture is brown: the tint makes it neutral)
}
local V0, V1 = 0.2, 0.8

local pool = {} -- [style/theme] = { ribbon, ... } not in use
local active = {} -- ribbons drawn now
local ready = setmetatable({}, { __mode = "k" }) -- [swing of a bundle] = its places as Vector3
local plains = setmetatable({}, { __mode = "k" }) -- [part] = { [event id] = Trail }
local loop = nil

------------------------------------------------------------------------------------------------ one streak: its bands, their attachments and beams
local function build(name, themeName)
	local style, theme = Recipes.Ribbons[name], Effects.theme(themeName)
	local ribbon = { key = name .. "/" .. tostring(themeName or "white"), bands = {}, byName = {}, throws = {}, layers = {}, cut = {} }
	local holder = Instance.new("Part")
	holder.Name = "Streak"
	holder.Size = Vector3.new(0.05, 0.05, 0.05)
	holder.Transparency = 1
	holder.Anchored, holder.CanCollide, holder.CanQuery, holder.CanTouch, holder.CastShadow = true, false, false, false, false
	holder.CFrame = CFrame.identity
	for _, band in style.bands do
		local b = { band = band, look = LOOKS[band.look or "soft"], ends = {}, starts = {}, beams = {}, fresh = {}, places = {}, share = {}, spots = band.wide and LINE or FLAT }
		local c = Effects.colour(band.col, theme)
		if b.look.tint then
			c = Color3.new(c.R * b.look.tint.R, c.G * b.look.tint.G, c.B * b.look.tint.B)
		end
		for i = 1, b.spots do
			local a = Instance.new("Attachment")
			a.Parent = holder
			b.ends[i], b.starts[i], b.places[i] = a, a, {}
			if band.wide then -- its pieces reach a hair over each other: cut straight, they would leave a notch in every bend
				b.starts[i] = Instance.new("Attachment")
				b.starts[i].Parent = holder
			end
			local q = (i - 1) / (b.spots - 1)
			b.share[i] = q * 0.45 + (0.5 - 0.5 * math.cos(q * math.pi)) * 0.55 -- closer together toward the two points
			if i > 1 then
				local beam = Instance.new("Beam")
				beam.Name = band.name
				beam.Attachment0, beam.Attachment1 = b.starts[i - 1], a
				beam.FaceCamera = band.wide ~= nil
				beam.Segments = band.wide and 10 or 8
				beam.Color = ColorSequence.new(c)
				beam.LightInfluence = 0
				beam.LightEmission = band.add
				beam.Brightness = band.bright or 1
				beam.Texture = b.look.id
				beam.TextureMode = Enum.TextureMode.Wrap
				beam.TextureLength = 5000
				beam.TextureSpeed = 0
				beam.ZOffset = band.z or 0
				beam.Enabled = false
				beam.Parent = holder
				b.beams[i] = beam
			end
		end
		table.insert(ribbon.bands, b)
		ribbon.byName[band.name] = b
	end
	for k = 1, THROW do
		local a = Instance.new("Attachment")
		a.Name = "Shards"
		a.Parent = holder
		ribbon.throws[k] = a
		for _, layer in Recipes.Effects[style.bits or ""] or {} do
			local e = Effects.emitter(layer, theme)
			if e then
				e.Parent = a
				table.insert(ribbon.layers, { emitter = e, layer = layer, at = a, k = k, owed = 0 })
			end
		end
	end
	ribbon.holder = holder
	holder.Parent = Effects.stage()
	return ribbon
end

local function take(name, themeName)
	local free = pool[name .. "/" .. tostring(themeName or "white")]
	local ribbon = free and table.remove(free)
	if not ribbon or not ribbon.holder.Parent then
		ribbon = build(name, themeName)
	end
	return ribbon
end

local function give(ribbon)
	for _, b in ribbon.bands do
		for i = 2, b.spots do
			b.beams[i].Enabled = false
		end
	end
	ribbon.part, ribbon.root, ribbon.base, ribbon.tip, ribbon.t = nil, nil, nil, nil, nil
	pool[ribbon.key] = pool[ribbon.key] or {}
	table.insert(pool[ribbon.key], ribbon)
end

------------------------------------------------------------------------------------------------ the curve
-- a smooth line through the places of a list, `at` = 1 .. #list: the place, and which way and how fast it goes on per place
local function curve(list, at)
	local n = #list
	local i = math.clamp(math.floor(at), 1, math.max(n - 1, 1))
	local f, b, c = at - i, list[i], list[i + 1] or list[i]
	local a, d = list[i - 1] or b * 2 - c, list[i + 2] or c * 2 - b
	local m, k = (c - a) / 2, (d - b) / 2
	local f2, f3 = f * f, f * f * f
	return b * (2 * f3 - 3 * f2 + 1) + m * (f3 - 2 * f2 + f) + c * (3 * f2 - 2 * f3) + k * (f3 - f2),
		b * (6 * f2 - 6 * f) + m * (3 * f2 - 4 * f + 1) + c * (6 * f - 6 * f2) + k * (3 * f2 - 2 * f)
end

-- when the head is at a place, and the other way round
local function whenAt(t, at)
	local i = math.clamp(math.floor(at), 1, math.max(#t - 1, 1))
	return t[i] + ((t[i + 1] or t[i]) - t[i]) * (at - i)
end

local function placeAt(t, now)
	local n = #t
	if n == 0 or now <= t[1] then
		return 1
	end
	for i = 2, n do
		if now < t[i] then
			return i - 1 + (now - t[i - 1]) / math.max(t[i] - t[i - 1], 1e-5)
		end
	end
	return n
end

local function vectors(list, scale)
	local out = {}
	for i, p in list do
		out[i] = Vector3.new(p[1], p[2], p[3]) * scale
	end
	return out
end

-- following a weapon that has no ready curve: its places in the world, one after the other
local function follow(ribbon)
	local part, t = ribbon.part, ribbon.t
	if not part or not part:IsDescendantOf(workspace) then
		ribbon.live = false
		return
	end
	local base, tip, n = part.CFrame * ribbon.from, part.CFrame * ribbon.to, #t
	if n > 1 and (t[n] - t[n - 1] < EVERY or (ribbon.tip[n] - ribbon.tip[n - 1]).Magnitude < STEP) then
		ribbon.base[n], ribbon.tip[n], t[n] = base, tip, ribbon.now
		return
	end
	table.insert(ribbon.base, base)
	table.insert(ribbon.tip, tip)
	table.insert(t, ribbon.now)
	if n >= MOST then
		table.remove(ribbon.base, 1)
		table.remove(ribbon.tip, 1)
		table.remove(t, 1)
	end
end

------------------------------------------------------------------------------------------------ every frame
local function rise(x)
	return math.sin(math.clamp(x, 0, 1) * math.pi / 2)
end

local function hide(b, from)
	for i = from, b.spots do
		if b.beams[i].Enabled then
			b.beams[i].Enabled = false
		end
	end
end

-- the places on the curve every band without a lag shares: worked out once a frame for all of them
local function cut(ribbon, b, clock, head)
	local places = ribbon.cut
	if places.now ~= ribbon.now then
		places.now = ribbon.now
		for i, share in b.share do
			local at = 1 + (head - 1) * share
			local place = places[i] or {}
			places[i] = place
			place.at, place.age = at, clock - whenAt(ribbon.t, at)
			place.base, place.tip = curve(ribbon.base, at), curve(ribbon.tip, at)
		end
	end
	return places
end

-- one band between its tail and its head; true while there is something of it to see or to come
local function lay(ribbon, b, show)
	local band, t, n = b.band, ribbon.t, #ribbon.t
	local clock = (ribbon.now - (band.lag or 0)) * ribbon.rate -- in the seconds of the swing
	local first, last = 1 + (band.a or 0) * (n - 1), 1 + (band.b or 1) * (n - 1)
	local head = math.min(placeAt(t, clock), last)
	local life = band.life * ribbon.life * ribbon.rate
	local far = last - first
	if ribbon.priority < (band.prio or 1) or head - first < 0.12 or far <= 0 then
		hide(b, 2)
		return clock < whenAt(t, last)
	end
	-- first where every place of it is ...
	local common = not (band.wide or band.lag or band.a or band.b) and cut(ribbon, b, clock, head)
	local places, under, on = b.places, band.under and ribbon.byName[band.under], band.on and ribbon.byName[band.on]
	for i = 1, b.spots do
		local at, age, base, tip
		if common then
			local c = common[i]
			at, age, base, tip = c.at, c.age, c.base, c.tip
		else
			at = first + (head - first) * b.share[i]
			age = clock - whenAt(t, at)
			base, tip = curve(ribbon.base, at), curve(ribbon.tip, at)
		end
		age = math.clamp(age / life, 0, 1)
		local taper = rise((at - first) / far / (band.tail or 0.45)) * rise((head - at) / far / (band.nose or 0.2))
		local full = taper * (1 - (band.thin or 1) * age ^ 1.3) -- how much of its width is left: it goes thin from the inside
		local y = tip - base
		local place = places[i]
		if band.wide then -- a line that always faces the camera, beside the middle of the hand or foot
			local mid = (band.mid or 0.5) + (band.grow or 0) * (1 - (1 - age) ^ 2)
			local p = base:Lerp(tip, mid)
			if (band.off or 0) ~= 0 then
				local _, db = curve(ribbon.base, at)
				local _, dt = curve(ribbon.tip, at)
				local side = db:Lerp(dt, mid):Cross(y)
				if side.Magnitude > 1e-4 then
					p += side.Unit * band.off * ribbon.scale
				end
			end
			place.p, place.wide = p, band.wide * ribbon.scale * full
		else
			local out = (band.grow or 0) * (1 - (1 - age) ^ 2) -- it drifts outward while it goes
			local gone, about = (band.to - band.from) * (1 - full), band.about or 1
			local outer = band.to + out - gone * (1 - about)
			local inner = band.from + out + gone * about
			if under then -- it ends where that band begins
				outer = math.max(math.min(outer, (under.places[i].inner or outer) + LAP + POINT * (1 - taper)), inner)
			elseif on then -- it lies right on that band, with the same middle, and reaches a little over both sides of it
				local more = band.more * taper
				inner, outer = (on.places[i].inner or inner) - more, (on.places[i].outer or outer) + more
			end
			place.inner, place.outer = inner, outer
			place.p, place.wide = base:Lerp(tip, (inner + outer) / 2), y.Magnitude * (outer - inner)
		end
		place.at, place.age, place.y = at, age, y
		place.clear = 1 - (1 - band.fade) * (1 - age) ^ (band.curve or 1.2) * show * math.min(1, taper * 1.6)
	end
	-- ... then which way its middle runs there, so that one piece goes on exactly where the last one ended
	local run, seen = 0, false
	for i = 1, b.spots do
		local place, last0, next1 = places[i], places[i - 1], places[i + 1]
		local d
		if last0 and next1 then
			local h0, h1 = math.max(place.at - last0.at, 1e-5), math.max(next1.at - place.at, 1e-5)
			d = ((place.p - last0.p) * (h1 / h0) + (next1.p - place.p) * (h0 / h1)) / (h0 + h1)
		elseif next1 then
			d = (next1.p - place.p) / math.max(next1.at - place.at, 1e-5)
		else
			d = (place.p - last0.p) / math.max(place.at - last0.at, 1e-5)
		end
		local x, y = d, place.y
		if x.Magnitude < 1e-4 then
			x = b.ends[i].CFrame.RightVector
		end
		local up = y - x.Unit * y:Dot(x.Unit)
		if up.Magnitude < 1e-3 then
			up = x:Cross(Vector3.new(0.3, 0.9, 0.2))
		end
		local at = CFrame.fromMatrix(place.p, x.Unit, up.Unit)
		b.ends[i].CFrame = at
		if band.wide then
			local over = x.Unit * math.min(place.wide * OVER, 0.05)
			b.ends[i].CFrame, b.starts[i].CFrame = at + over, at - over
		end
		if not band.wide and y.Magnitude > 1e-3 then -- the band runs a little askew over the blade: as wide as it looks there
			place.wide *= math.abs(up.Unit:Dot(y.Unit))
		end
		place.d = d.Magnitude
		if last0 then
			local beam = b.beams[i]
			local ok = place.clear < 0.995 or last0.clear < 0.995
			if ok then
				local step = (place.at - last0.at) / 3
				beam.CurveSize0, beam.CurveSize1 = last0.d * step, place.d * step
				beam.Width0, beam.Width1 = last0.wide, place.wide
				beam.Transparency = NumberSequence.new(last0.clear, place.clear)
				seen = true
			end
			if beam.Enabled ~= ok then
				beam.Enabled = ok
				b.fresh[i] = 0
			end
			-- after Enabled, and again for some frames: a beam that is switched on forgets its offset, and then a wide band shows the empty edge of its picture (seen in Studio)
			if ok and (b.fresh[i] < 4 or not b.look.row) then
				b.fresh[i] += 1
				beam:SetTextureOffset(b.look.row or (V0 + (band.v or 0) + run / b.long + (band.drift or 0) * place.age) % 1)
			end
			run += (place.p - last0.p).Magnitude * 1.01
		end
	end
	return seen or clock < whenAt(t, last)
end

-- shards fly off where the head has just passed: `per` of them for every stud, forward and a little outward
local function throw(ribbon, before, head)
	local from, to = curve(ribbon.tip, before), curve(ribbon.tip, head)
	local studs = (to - from).Magnitude / ribbon.scale
	for k, a in ribbon.throws do
		local at = before + (head - before) * (k - 0.5) / THROW
		local base = curve(ribbon.base, at)
		local tip, d = curve(ribbon.tip, at)
		local y = tip - base
		if d.Magnitude > 1e-4 and y.Magnitude > 1e-3 then
			local way = (d.Unit + y.Unit * 0.45).Unit
			local side = way:Cross(y)
			if side.Magnitude > 1e-3 then
				a.CFrame = CFrame.fromMatrix(base:Lerp(tip, 0.55 + 0.5 * math.random()), side.Unit, way)
			end
		end
	end
	for _, l in ribbon.layers do
		if ribbon.priority >= (l.layer.prio or 1) then
			l.owed += studs * (l.layer.per or 1) * ribbon.count / THROW
			local n = math.floor(l.owed + (l.k - 1) / THROW)
			if n > 0 then
				l.owed -= n
				l.emitter.TimeScale = Effects.TimeScale
				l.emitter:Emit(n)
			end
		end
	end
end

local function step(dt)
	for k = #active, 1, -1 do
		local ribbon = active[k]
		ribbon.now += dt * Effects.TimeScale
		if ribbon.live then
			follow(ribbon)
			if ribbon.ends and ribbon.now >= ribbon.ends then
				ribbon.live = false
			end
		end
		local t = ribbon.t
		local alive = ribbon.live
		if #t > 1 then
			local clock = ribbon.now * ribbon.rate
			local root = ribbon.root
			if root and root.Parent and clock <= t[#t] + 0.03 then -- it goes with the body while it is drawn, then it stays where it is
				ribbon.holder.CFrame = root.CFrame
			end
			local head = placeAt(t, clock)
			if head > ribbon.head and #ribbon.layers > 0 and (ribbon.part or head > 1 + 0.15 * (#t - 1)) then
				throw(ribbon, ribbon.head, head)
			end
			ribbon.head = head
			local show = math.clamp(0.2 + 0.8 * (clock - t[1]) / RAMP, 0, 1)
			for _, b in ribbon.bands do
				if lay(ribbon, b, show) then
					alive = true
				end
			end
		end
		if not alive then
			table.remove(active, k)
			give(ribbon)
		end
	end
	if #active == 0 and loop then
		loop:Disconnect()
		loop = nil
	end
end

------------------------------------------------------------------------------------------------ the plain trail
local function attachment(part, name, position)
	local a = Instance.new("Attachment")
	a.Name = name
	a.Position = position
	a.Parent = part
	return a
end

local function plain(part, event)
	local byId = plains[part]
	if not byId then
		byId = {}
		plains[part] = byId
	end
	local t = byId[event.id]
	if t and t.Parent then
		return t
	end
	t = Instance.new("Trail")
	t.Name = "AnimForgeTrail"
	t.Attachment0, t.Attachment1 = attachment(part, "AnimForgeIn", Parts.vector(event.base)), attachment(part, "AnimForgeOut", Parts.vector(event.tip))
	local c, f, w = event.color or { 255, 255, 255 }, event.transparency or { 0.15, 1 }, event.width or { 1, 0.25 }
	t.Color = ColorSequence.new(Color3.fromRGB(c[1] or 255, c[2] or 255, c[3] or 255))
	t.Transparency = NumberSequence.new(f[1] or 0.15, f[2] or 1)
	t.WidthScale = NumberSequence.new(w[1] or 1, w[2] or 0.25)
	t.LightEmission, t.LightInfluence, t.MinLength, t.FaceCamera, t.Enabled = 0.6, 0, 0.02, false, false
	t.Parent = part
	byId[event.id] = t
	return t
end

------------------------------------------------------------------------------------------------
-- makes what an event needs before the first swing
function Ribbons.prepare(part, event)
	if event.style and Recipes.Ribbons[event.style] then
		give(take(event.style, event.theme))
	elseif part then
		plain(part, event)
	end
end

-- the swing of an event's path that comes at this moment of the move (a combo has one for each strike), as Vector3s
local function swing(event, ctx)
	local best, off = nil, math.huge
	for _, s in event.path or {} do
		local d = math.abs(s.from - (ctx and ctx.Time or 0))
		if d < off then
			best, off = s, d
		end
	end
	if best and not ready[best] then
		ready[best] = { base = vectors(best.base, 1), tip = vectors(best.tip, 1) }
	end
	return best, ready[best]
end

-- on; returns the function that turns it off (after the event's tail). Without an `until` it ends by itself
function Ribbons.start(part, event, tier, ctx)
	if not part then
		return nil
	end
	local tail, seconds = tonumber(event.tail) or 0, tonumber(event.duration) or 0.25
	if not (event.style and Recipes.Ribbons[event.style]) then
		local t = plain(part, event)
		t.Lifetime = math.clamp((tonumber(event.lifetime) or 0.16) / math.max(Effects.TimeScale, 0.01), 0.01, 20)
		t:Clear()
		t.Enabled = true
		local function off()
			Effects.after(tail, function()
				t.Enabled = false
			end)
		end
		if event["until"] == nil then
			Effects.after(seconds, off)
		end
		return off
	end
	local ribbon = take(event.style, event.theme)
	ribbon.life, ribbon.priority, ribbon.count = tonumber(event.lifetime) or 1, tier.priority, tier.count
	if #active >= CROWD then -- a big fight: the glow, the thin lines and the gust of the next ones are left out, the crescent stays
		ribbon.priority = math.min(ribbon.priority, #active >= 2 * CROWD and 1 or 2)
	end
	ribbon.now, ribbon.head, ribbon.ends, ribbon.rate, ribbon.scale = 0, 1, nil, 1, 1
	ribbon.cut.now = nil
	local root = ctx and ctx.Character and ctx.Character:FindFirstChild("HumanoidRootPart")
	local got, places = swing(event, ctx)
	local long = 26
	if got and root then
		local s = math.clamp(root.Size.Y / 2, 0.3, 4)
		ribbon.live, ribbon.root, ribbon.scale = false, root, s
		ribbon.rate = (ctx.Speed or 1) / math.max(Effects.TimeScale, 0.01) -- the blade runs at the play's speed, the light that stays at the effects'
		ribbon.t, ribbon.base, ribbon.tip = got.t, places.base, places.tip
		if math.abs(s - 1) > 0.02 then
			ribbon.base, ribbon.tip = vectors(got.base, s), vectors(got.tip, s)
		end
		long = 0
		for i = 2, #ribbon.tip do
			long += (ribbon.tip[i] - ribbon.tip[i - 1]).Magnitude
		end
	else
		ribbon.live, ribbon.part, ribbon.from, ribbon.to = true, part, Parts.vector(event.base), Parts.vector(event.tip)
		ribbon.t, ribbon.base, ribbon.tip = {}, {}, {}
		ribbon.holder.CFrame = CFrame.identity
		if event["until"] == nil then
			ribbon.ends = seconds + tail
		end
	end
	for _, b in ribbon.bands do
		if not b.look.row then
			b.long = math.max(long, 1) / (V1 - V0) -- studs of one whole picture
			for i = 2, b.spots do
				b.beams[i].TextureLength = b.long
			end
		end
	end
	for _, l in ribbon.layers do
		l.owed = 0
	end
	table.insert(active, ribbon)
	if not loop then
		loop = RunService.PreRender:Connect(step)
	end
	return function()
		if ribbon.live and ribbon.part == part and not ribbon.ends then
			ribbon.ends = ribbon.now + tail
		end
	end
end

return Ribbons
