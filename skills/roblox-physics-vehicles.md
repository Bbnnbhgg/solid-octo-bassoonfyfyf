---
id: roblox-physics-vehicles
name: "Vehicles, Constraints & Suspension"
category: "Gameplay"
tagline: "Hinge/Cylindrical + SpringConstraint chassis tuning, custom tire friction, low COM & safe VehicleSeat ownership."
mode: auto
builtin: true
enabled: false
---

# Vehicles, Constraints & Suspension

## Core Rules
- Rig wheels via `HingeConstraint` / `CylindricalConstraint` + tuned `SpringConstraint` (`Stiffness`, `Damping`, `FreeLength`); assign self-collision exclusions with `PhysicsService`.
- Lower center of mass (`Massless = true` upper bodywork), set high grip friction (`1.2..1.8`) on tires, low friction on underside skid plates.
- Transfer `SetNetworkOwner(driver)` ONLY while `VehicleSeat.Occupant` is verified and immediately reset ownership to `nil` on exit.

## Anti-Slop Rejection Gates
- Zero unoccupied client-owned vehicles; zero erratic `BodyVelocity` chassis overrides.
