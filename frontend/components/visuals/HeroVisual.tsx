"use client";

import React, { useRef, useMemo } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { Float, Sphere, MeshDistortMaterial, PerspectiveCamera } from '@react-three/drei';
import * as THREE from 'three';

function AnimatedNode() {
  const meshRef = useRef<THREE.Mesh>(null);
  
  // Use useMemo for geometry to prevent re-creation
  const particles = useMemo(() => {
    const temp = [];
    for (let i = 0; i < 50; i++) {
      const t = i * Math.PI * (3 - Math.sqrt(5));
      const z = 1 - (2 * (i + 0.5)) / 50;
      const radius = Math.sqrt(1 - z * z);
      const x = Math.cos(t) * radius * 2;
      const y = Math.sin(t) * radius * 2;
      temp.push(new THREE.Vector3(x, y, z * 2));
    }
    return temp;
  }, []);

  useFrame((state) => {
    if (meshRef.current) {
      meshRef.current.rotation.x = state.clock.getElapsedTime() * 0.2;
      meshRef.current.rotation.y = state.clock.getElapsedTime() * 0.3;
    }
  });

  return (
    <group>
      <Float speed={2} rotationIntensity={1} floatIntensity={2}>
        <Sphere args={[1.5, 64, 64]} ref={meshRef}>
          <MeshDistortMaterial
            color="#6366f1"
            attach="material"
            distort={0.3}
            speed={1.5}
            roughness={0.5}
            metalness={0.5}
            emissive="#6366f1"
            emissiveIntensity={0.2}
          />
        </Sphere>
      </Float>
      
      {/* Orbital Particles */}
      {particles.map((pos, i) => (
        <Float key={i} speed={3} rotationIntensity={2} floatIntensity={1}>
          <mesh position={pos}>
            <sphereGeometry args={[0.02, 8, 8]} />
            <meshStandardMaterial color="#374175" emissive="#374175" emissiveIntensity={2} />
          </mesh>
        </Float>
      ))}
    </group>
  );
}

export default function HeroVisual() {
  return (
    <div className="absolute inset-0 z-0 opacity-40 pointer-events-none">
      <Canvas>
        <PerspectiveCamera makeDefault position={[0, 0, 5]} />
        <ambientLight intensity={0.5} />
        <pointLight position={[10, 10, 10]} intensity={1} color="#6366f1" />
        <pointLight position={[-10, -10, -10]} intensity={0.5} color="#cbd5e1" />
        <spotLight position={[0, 5, 0]} intensity={1.5} angle={0.3} penumbra={1} castShadow />
        <AnimatedNode />
      </Canvas>
    </div>
  );
}
