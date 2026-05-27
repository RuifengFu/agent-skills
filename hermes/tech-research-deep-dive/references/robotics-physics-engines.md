# Robotics Physics Engines — Knowledge Bank

Survey conducted: May 2025. Data points verified against GitHub and official docs.


## Market Landscape

| Engine | GitHub | Stars | Language | License | Primary Use |
|--------|--------|-------|----------|---------|-------------|
| MuJoCo | google-deepmind/mujoco | 13.5k | C/C++ | Apache 2.0 | Academic RL, robotics research |
| Bullet3/PyBullet | bulletphysics/bullet3 | 13k+ | C/C++ | zlib | Rapid prototyping, games |
| Isaac Lab | NVIDIA-Omniverse/IsaacLab | 3k+ | Python/C++ | NVIDIA | Industrial, large-scale RL |
| Drake | RobotLocomotion/drake | 3k+ | C++/Python | BSD 3 | Control research |
| Gazebo (gz-sim) | gazebosim/gz-sim | 1k+ | C++ | Apache 2.0 | ROS ecosystem |
| DART | dartsim/dart | 1.0k | C++20 | BSD 2 | Academic, animation+robotics |
| Newton (NEW) | NVIDIA + DeepMind + Disney | TBD | Python (Warp) | TBD (open) | Next-gen unified platform |

Adoption: MuJoCo dominates academic RL. Gazebo dominates ROS-based robotics. Isaac Sim dominates industrial sim-to-real.


## Core Architecture Patterns

### Coordinate Representation
- **Minimal/Generalized coords** (MuJoCo, DART, Drake): Joint angles as variables, O(N) Featherstone algorithm. Best for tree-structured robots.
- **Maximal coords** (ODE, Bullet default, Gazebo): 6 DOF per body + constraints. Simpler but slower, supports arbitrary topology.

### Contact Models
- **Hard contact + LCP** (Bullet, ODE, Gazebo): No penetration allowed, NP-hard to solve, prone to jitter.
- **Soft contact + convex optimization** (MuJoCo): Allows small penetration, stable, physically realistic for deformable materials. MuJoCo's key innovation.

### Collision Detection
Two-phase: Broad phase (AABB/BVH pruning) → Narrow phase (GJK/EPA for exact contact).

### Numerical Integration
Semi-implicit Euler (symplectic) is standard for robotics. Fixed timestep 0.001-0.01s.


## How to Build a Physics Engine (Roadmap)

Phase 1 (1-2mo): Rigid body representation, simple collision (sphere-sphere, sphere-plane), joints (revolute, fixed), forward kinematics, semi-implicit Euler integrator, basic URDF parser.

Phase 2 (2-3mo): Featherstone algorithm for multibody dynamics, GJK/EPA collision detection, constraint solver (Sequential Impulse or PGS), friction model, actuator models (position/velocity/torque control).

Phase 3 (optional GPU): SoA data layout, GPU collision (parallel BVH), batch environment management. Reference: NVIDIA Warp architecture.

Phase 4 (production): Python bindings (pybind11), Gym interface, GUI editor, documentation, profiling tools.

**Recommendation**: Fork MuJoCo (Apache 2.0) rather than building from scratch. Study its mj_step pipeline and mjModel/mjData data structures.


## Key Technical References

- MuJoCo computation docs: https://mujoco.readthedocs.io/en/latest/computation.html
- MuJoCo paper: Todorov 2012 "MuJoCo: A physics engine for model-based control"
- Featherstone: "Rigid Body Dynamics Algorithms" (book)
- Newton announcement: https://developer.nvidia.com/blog/announcing-newton-an-open-source-physics-engine-for-robotics-simulation/ (March 2025)
- 9-engine review: https://microcosm.ai/a-review-of-nine-physics-engines-for-reinforcement-learning-research/
- SimBenchmark: https://leggedrobotics.github.io/SimBenchmark/about/sims.html
