--[[ VFXProvider: the adapter AnimForge plays VFX events through, and the built-in provider (VFXProvider.Builtin).

	provider.Play(event, ctx) -> stop?     required. Play this event now. For an event with an `until` marker (a trail from the
	                                       strike's start until Hit) return a function: AnimForge calls it when that marker
	                                       is reached, or when the play ends first.
	provider.Preload(events, ctx)          optional. Called before a bundle plays: pool everything (nothing is created or
	                                       randomised during playback).
	provider.Stop(ctx)                     optional. Every play on this character ended.

  ctx = { Character, Rig ("R6"/"R15"), Bundle (name), Part (the BasePart event.part names, mapped to the rig), Own (true on the
          client that plays it, and for the player whose character it is), Distance (studs from this client's character),
          Key (play id), Speed, Time (seconds into the animation), Hitstop(seconds, speed) (holds this play's animation for a moment) }
  Calls happen on clients only, through pcall. Change provider: AnimForge.SetVFXProvider(provider).

  Built-in kinds (bundle events, see animforge/bundle/vfx.py): trail, aura, impact, effect, ground, chunks and crater inside them, flash, ghosts,
  tracer, and the screen effects impact_frame, shake, hitstop, fov.
  Screen effects reach the player who plays it and players within event.near studs (weaker with distance); who = "owner" keeps
  them to the player who plays it. Quality tiers (AnimForge.SetQuality): 1 low / 2 medium / 3 high scale shake (0.5 / 0.8 / 1)
  and particle counts (0.35 / 0.65 / 1) and skip layers above their Priority.
]]
local Chunks = require(script.Parent.Chunks)
local Effects = require(script.Parent.Effects)
local Parts = require(script.Parent.Parts)
local Recipes = require(script.Parent.Recipes)
local Ribbons = require(script.Parent.Ribbons)
local Screen = require(script.Parent.Screen)
local Shake = require(script.Parent.Shake)

local VFXProvider = {}

VFXProvider.TIERS = {
	{ shake = 0.5, count = 0.35, priority = 1 },
	{ shake = 0.8, count = 0.65, priority = 2 },
	{ shake = 1, count = 1, priority = 3 },
}
VFXProvider.Quality = 3

local warned = {}

function VFXProvider.tier()
	return VFXProvider.TIERS[VFXProvider.Quality] or VFXProvider.TIERS[3]
end

-- 0..1: how much of a screen effect this client gets
function VFXProvider.reach(event, ctx)
	if ctx.Own then
		return 1
	end
	if event.who == "owner" then
		return 0
	end
	local near = tonumber(event.near) or 20
	local distance = ctx.Distance
	if not distance or distance > near then
		return 0
	end
	return 1 - 0.7 * distance / near
end

function VFXProvider.check(provider)
	if type(provider) ~= "table" or type(provider.Play) ~= "function" then
		return false, "a VFX provider is a table with a Play(event, ctx) function"
	end
	for _, name in { "Preload", "Stop" } do
		if provider[name] ~= nil and type(provider[name]) ~= "function" then
			return false, "provider." .. name .. " must be a function or nil"
		end
	end
	return true
end

function VFXProvider.call(provider, method, ...)
	local fn = provider and provider[method]
	if type(fn) ~= "function" then
		return nil
	end
	local ok, result = pcall(fn, ...)
	if not ok then
		local key = tostring(provider) .. method
		if not warned[key] then
			warned[key] = true
			warn("[AnimForge] VFX provider " .. method .. " failed: " .. tostring(result))
		end
		return nil
	end
	return result
end

------------------------------------------------------------------------------------------------ built-in
local Builtin = {}
local FAR = 220 -- studs: effects further away than this are not made at all

-- how big the character is next to a normal one (a scaled avatar gets scaled effects)
local function bodyScale(ctx)
	local root = ctx.Character:FindFirstChild("HumanoidRootPart")
	if not root then
		return 1
	end
	return math.clamp(root.Size.Y / 2, 0.3, 4)
end

-- an event's `dir` ({ x, y, z } as seen by the character: x right, y up, z back) in the world; straight up without one
local function direction(event, ctx)
	local root = ctx.Character:FindFirstChild("HumanoidRootPart")
	local d = Parts.vector(event.dir)
	if d.Magnitude < 0.01 or not root then
		return Vector3.yAxis
	end
	return root.CFrame:VectorToWorldSpace(d).Unit
end

-- a CFrame at a point whose up axis is `up`
local function standing(at, up)
	local side = up:Cross(Vector3.zAxis)
	if side.Magnitude < 0.05 then
		side = up:Cross(Vector3.xAxis)
	end
	return CFrame.fromMatrix(at, side.Unit, up)
end

-- an event with element = true is there for the themes that have one: "Hit" is Hit_fire in the theme fire, and nothing in blue
local function named(e)
	if not e.element then
		return e.effect
	end
	local name = tostring(e.effect) .. "_" .. tostring(e.theme)
	if Recipes.Effects[name] then
		return name
	end
	return nil
end

local function burst(event, ctx, tier)
	local at = ctx.At or Parts.point(ctx.Part, event.point)
	if not at then
		return
	end
	local up, ground = direction(event, ctx), nil
	if event.kind == "ground" or event.needs_ground then
		ground = Chunks.ground(at, ctx.Character)
		if event.kind == "ground" then
			if not ground then
				return -- in the air: nothing to kick up
			end
			at, up = ground.Position + ground.Normal * 0.08, ground.Normal
		end
	end
	Effects.burst(named(event) or "SlashHit", standing(at, up), {
		strength = (tonumber(event.strength) or 1) * bodyScale(ctx), tier = tier, theme = event.theme, ground = ground, follow = event.follow and ctx.Part or nil,
	})
end

function Builtin.Preload(events, ctx)
	for _, e in events do
		if e.element and not named(e) then
			continue
		end
		local part = Parts.find(ctx.Character, e.part, ctx.Rig)
		if e.kind == "trail" then
			Ribbons.prepare(part, e)
		elseif e.kind == "aura" then
			Effects.stream(part, e, named(e))
		elseif e.kind == "impact" or e.kind == "effect" or e.kind == "ground" then
			Effects.prepare(named(e) or "SlashHit", e.theme)
		elseif e.kind == "ghosts" then
			Screen.prepareGhosts(ctx.Character, tonumber(e.count))
		end
	end
end

local function play(e, ctx, tier)
	local kind = e.kind
	if kind == "trail" then
		return Ribbons.start(ctx.Part, e, tier, ctx)
	elseif kind == "aura" then
		return Effects.startStream(ctx.Part, e, tier, named(e))
	elseif kind == "impact" or kind == "effect" or kind == "ground" then
		burst(e, ctx, tier)
	elseif kind == "ghosts" then
		Screen.ghosts(ctx.Character, e)
	elseif kind == "flash" then
		Screen.bodyFlash(ctx.Character, e.duration, e.theme, tonumber(e.strength))
	elseif kind == "tracer" then
		local at = Parts.point(ctx.Part, e.point)
		if at then
			Screen.tracer(at, direction(e, ctx), e, ctx.Character)
		end
	elseif kind == "hitstop" then
		if ctx.Own and ctx.Hitstop then
			ctx.Hitstop(tonumber(e.duration) or 0.06, tonumber(e.speed) or 0.05)
		end
	else
		local s = VFXProvider.reach(e, ctx)
		if s <= 0 then
			return nil
		end
		if kind == "impact_frame" then
			Screen.impactFrame(ctx.Character, tonumber(e.duration) or 0.05, (tonumber(e.strength) or 0.4) * s)
		elseif kind == "shake" then
			local strength = (tonumber(e.strength) or 1) * s * tier.shake
			Shake.add(strength, tonumber(e.duration) or 0.35, tonumber(e.decay) or 0.09, tonumber(e.frequency) or 18)
		elseif kind == "fov" then
			Screen.fov((tonumber(e.degrees) or 4) * s, tonumber(e.duration) or 0.25)
		end
	end
	return nil
end

function Builtin.Play(e, ctx)
	local tier = VFXProvider.tier()
	if ctx.Distance and ctx.Distance > FAR or (tonumber(e.prio) or 1) > tier.priority or e.element and not named(e) then
		return nil
	end
	local delay = tonumber(e.delay) or 0
	if delay <= 0 then
		return play(e, ctx, tier)
	end
	local stop, over = nil, false -- it comes `delay` seconds after its marker; one that has ended by then still shows its tail
	Effects.after(delay / math.max((ctx.Speed or 1) / math.max(Effects.TimeScale, 0.01), 0.05), function()
		if ctx.Character:IsDescendantOf(workspace) then
			stop = play(e, ctx, tier)
			if over and stop then
				stop()
			end
		end
	end)
	if e["until"] == nil and e.kind ~= "aura" then
		return nil
	end
	return function()
		over = true
		if stop then
			stop()
		end
	end
end

VFXProvider.Builtin = Builtin

return VFXProvider
