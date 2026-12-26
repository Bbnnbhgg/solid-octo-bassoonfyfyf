# Audio, Game Feel, Social and LiveOps (Engines 36-40)

## Engine 36 - Audio
- Organize with `SoundGroup`s (Music, SFX, UI, Voice) so players and settings can control each channel.
- 3D sounds: set `RollOffMode` and min/max distance; 2D sounds for UI. Attach to the object that makes the noise.
- Preload important sounds; pool short SFX instead of creating a new Sound per hit.
- Music: crossfade between zones/states by tweening volume; never hard-cut.
- Use only assets you own or that are available to you, and check the current audio permissions/privacy rules for uploaded audio.
- Keep peak loudness reasonable; test with headphones and phone speakers.

## Engine 37 - Game Feel ("Juice")
- Layer feedback on every important action: animation + sound + particles + camera + a tiny time effect.
- Hitstop: freeze/slow the attacker and victim animations for 2-5 frames on impact.
- Screen shake scales with damage and decays fast. Small FOV kicks for speed or heavy hits.
- Anticipation before, follow-through after. Keep response latency low: show the effect on the client immediately.
- Tune with a table of numbers (duration, strength, curve) in a config module so tweaks are quick.

## Engine 38 - Tutorials and Onboarding
- First 60 seconds: let the player do the core action before explaining it.
- Teach one mechanic at a time with contextual prompts (`ProximityPrompt`, highlights, arrows), always skippable.
- Track funnel steps (spawned, moved, first action, first reward, returned) to find where players quit.
- Do not block the player with long text. Show, then tell.

## Engine 39 - Social and Multiplayer
- `TeleportService` for moving between places and reserved servers (private matches, dungeons).
- `MessagingService` for cross-server messages; `MemoryStoreService` for queues, matchmaking and temporary shared state.
- Parties and friends: `SocialService`, friend checks via `Player:IsFriendsWith`.
- Chat via `TextChatService`; respect Roblox moderation and filtering for any user text you display.
- Keep matches robust to players leaving: handle disconnects, forfeits and reconnects.

## Engine 40 - Events and LiveOps
- Time-based events: use `os.time()`/`DateTime` on the server; events are data (start, end, rewards).
- Feature flags and tuning values stored in a config (DataStore or a published config module) so you can change balance without republishing.
- Seasonal/limited rewards need a claim record in the player's data to prevent duplicates.
- Plan rollback: every live change can be turned off quickly.
- Announce events in-game and track participation with analytics.
