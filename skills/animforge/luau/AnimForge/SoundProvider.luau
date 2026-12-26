--[[ SoundProvider: the adapter AnimForge plays sound events through. Any table with a Play function is a provider:

	provider.Play(event, character, part)   required. Play this event's sound now.
	provider.Preload(events, character)     optional. Called before a bundle plays: make and pool Sounds, preload content.
	provider.Stop(character)                optional. Every play on this character ended: cut sounds that would ring on.

  event      a sound event from the bundle: { id, marker, sound, part, volume, pitch, pitch_random, volume_random,
             spatial = "3D" | "2D", ...any field you add with af or in the clip's manifest }
             sound is a logical name (footstep, whoosh, impact, thud, or any name your provider knows) or a content id
  character  the Model that plays the bundle
  part       the BasePart event.part names, already mapped to R6 or R15 (Parts.luau), or the HumanoidRootPart

  AnimForge calls providers on clients only (never on the server), through pcall: a provider that errors warns once and
  never stops the animation. Change provider: AnimForge.SetSoundProvider(provider). Built-in: BuiltinSounds.luau.
  How to connect a third-party SFX system: docs/SOUNDS.md in the AnimForge folder.
]]
local SoundProvider = {}

local warned = {}

-- true, or false + why
function SoundProvider.check(provider)
	if type(provider) ~= "table" then
		return false, "a sound provider is a table, got " .. typeof(provider)
	end
	if type(provider.Play) ~= "function" then
		return false, "a sound provider needs a Play(event, character, part) function"
	end
	for _, name in { "Preload", "Stop" } do
		if provider[name] ~= nil and type(provider[name]) ~= "function" then
			return false, "provider." .. name .. " must be a function or nil"
		end
	end
	return true
end

-- provider[method](...) in a pcall; a failure warns once per provider + method
function SoundProvider.call(provider, method, ...)
	local fn = provider and provider[method]
	if type(fn) ~= "function" then
		return nil
	end
	local ok, result = pcall(fn, ...)
	if not ok then
		local key = tostring(provider) .. method
		if not warned[key] then
			warned[key] = true
			warn("[AnimForge] sound provider " .. method .. " failed: " .. tostring(result))
		end
		return nil
	end
	return result
end

-- base +- spread (a fraction: 0.1 = +-10 %), for providers that honour pitch_random / volume_random
function SoundProvider.vary(base, spread, rng)
	base = tonumber(base) or 1
	spread = tonumber(spread) or 0
	if spread <= 0 then
		return base
	end
	local r = rng and rng:NextNumber() or math.random()
	return base * (1 + (r * 2 - 1) * spread)
end

return SoundProvider
