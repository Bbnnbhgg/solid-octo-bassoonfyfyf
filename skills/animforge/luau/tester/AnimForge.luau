--[[ AnimForge add-on for the Animation Tester (made against Tools/anim_tester/API.md). Shows while the AnimForge pack is
     selected. Plays bundles through the AnimForge runtime (ReplicatedStorage.AnimForge.Runtime): the animation, its markers and
     its sound + VFX events, on every dummy on the stage (or on you in Me mode, which also tells the server and other players).
       Play bundle with sounds + VFX   the chosen bundle (or the selected AnimForge animation) on every dummy; a weapon bundle
                                       equips its prop first (AnimKit.Props.AnimForge.<Prop>)
       Stop                            stops what this panel started
       Sounds on/off, VFX on/off       the runtime's own switches (AnimForge.SetEnabled)
       Log events                      one log line per sound / VFX event as it fires (marker -> event)
     The tester's own Play button plays the same KeyframeSequences without events; this panel is the "with events" check. ]]
local ReplicatedStorage = game:GetService("ReplicatedStorage")

return {
	Pack = "AnimForge",
	Init = function(api)
		local root = ReplicatedStorage:WaitForChild("AnimForge", 10)
		local module = root and root:WaitForChild("Runtime", 10)
		if not module then
			api.Note("The AnimForge runtime is not in this place: build it with `python af.py tester`.")
			return
		end
		local AnimForge = require(module)
		AnimForge.Start()

		local names = AnimForge.List()
		local current = names[1]
		local handles = {}
		local logEvents = true
		local info = nil
		local choice = nil

		local function describe()
			local bundle = current and AnimForge.Get(current)
			if not bundle then
				return "No bundles yet: run `python af.py bundle <clip> --suggest-sounds --suggest-vfx`, then `python af.py tester`."
			end
			local lines = {}
			for _, e in bundle.Sound do
				table.insert(lines, string.format("%s -> %s (%s)", e.marker, tostring(e.sound), tostring(e.part or "Root")))
			end
			for _, e in bundle.VFX do
				local span = ""
				if e["until"] then
					span = " until " .. e["until"]
				end
				table.insert(lines, string.format("%s -> %s%s", e.marker, tostring(e.kind), span))
			end
			local rigs = {}
			for rig in bundle.Rigs do
				table.insert(rigs, rig)
			end
			table.sort(rigs)
			local head = string.format("%s (%s)%s: %d sound, %d VFX events", bundle.Name, table.concat(rigs, ", "),
				bundle.Prop and (" holds " .. bundle.Prop) or "", #bundle.Sound, #bundle.VFX)
			if #lines == 0 then
				return head
			end
			return head .. "\n" .. table.concat(lines, "\n")
		end

		local function refresh()
			if info then
				info.Set(describe())
			end
		end

		local function stopAll()
			for _, h in handles do
				h:Stop(0.1)
			end
			table.clear(handles)
		end

		local function play()
			local bundle = current and AnimForge.Get(current)
			if not bundle then
				api.Log("No bundle to play (af bundle <clip>, then af tester)")
				return
			end
			api.Stop()
			stopAll()
			local dummies = api.Dummies()
			if #dummies == 0 then
				api.Log("No dummies on the stage")
				return
			end
			local played = 0
			for _, dummy in dummies do
				if bundle.Prop then
					api.Equip(dummy, bundle.Prop, true)
				end
				local h = AnimForge.Play(dummy.Model, current, { Speed = api.Speed() })
				if h then
					played += 1
					table.insert(handles, h)
					h.Ended:Connect(function(reason)
						local i = table.find(handles, h)
						if i then
							table.remove(handles, i)
						end
						if reason ~= "finished" and reason ~= "stopped" and reason ~= "replaced" then
							api.Log(string.format("%s on %s ended: %s", current, dummy.Rig, reason))
						end
					end)
				end
			end
			api.Log(string.format("AnimForge: %s on %d of %d dummies", current, played, #dummies))
		end

		api.Section("AnimForge bundles")
		info = api.Note(describe())
		if #names > 0 then
			choice = api.Choice("Bundle", names, current, function(value)
				current = value
				refresh()
			end)
		end
		api.Button("Play bundle with sounds + VFX", play, { Tip = "The bundle through the AnimForge runtime on every dummy: animation, markers, sounds, VFX" })
		api.Button("Stop", stopAll)
		api.Toggle("Sounds on/off", true, function(on)
			AnimForge.SetEnabled("Sounds", on)
			api.Log("AnimForge sounds " .. (on and "on" or "off"))
		end, { Tip = "Mutes the bundle's sound events (the animation and VFX keep playing)" })
		api.Toggle("VFX on/off", true, function(on)
			AnimForge.SetEnabled("VFX", on)
		end)
		api.Toggle("Log events", true, function(on)
			logEvents = on
		end)

		AnimForge.Fired:Connect(function(fired)
			if logEvents then
				local e = fired.Event
				local what = e.sound or e.kind or "?"
				api.Log(string.format("%s %s -> %s %s", fired.Bundle, fired.Marker, fired.Kind, tostring(what)))
			end
		end)

		api.OnSelect(function(anim)
			if anim and anim.Pack == "AnimForge" and AnimForge.Get(anim.Name) then
				current = anim.Name
				if choice then
					choice.Set(current)
				end
				refresh()
			end
		end)
		api.OnLeave(stopAll)
	end,
}
