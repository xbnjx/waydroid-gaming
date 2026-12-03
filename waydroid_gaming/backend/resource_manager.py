"""
System Resource Manager
Safely inspects host CPU and RAM, computes non-destructive limits, and interfaces with cgroups v2.
"""

import os
import psutil
import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger("WaydroidGaming.ResourceManager")


class ResourceProfile:
    ECO = "eco"
    BALANCED = "balanced"
    PERFORMANCE = "performance"
    CUSTOM = "custom"


class ResourceManager:
    def __init__(self):
        self._cpu_count_logical = psutil.cpu_count(logical=True) or 2
        self._cpu_count_physical = psutil.cpu_count(logical=False) or 1
        self._ram_total_bytes = psutil.virtual_memory().total
        self._ram_total_gb = round(self._ram_total_bytes / (1024 ** 3), 1)

    @property
    def host_cpu_info(self) -> Dict[str, Any]:
        return {
            "logical_cores": self._cpu_count_logical,
            "physical_cores": self._cpu_count_physical,
            "percent_current": psutil.cpu_percent(interval=None)
        }

    @property
    def host_ram_info(self) -> Dict[str, Any]:
        vm = psutil.virtual_memory()
        return {
            "total_gb": self._ram_total_gb,
            "available_gb": round(vm.available / (1024 ** 3), 1),
            "used_gb": round(vm.used / (1024 ** 3), 1),
            "percent_current": vm.percent
        }

    def get_safe_cpu_options(self) -> List[int]:
        """
        Compute safe CPU thread options based strictly on host capacity.
        Always leaves at least 1-2 cores free for Linux host responsiveness.
        """
        options = []
        # Minimum is always 1 core
        options.append(1)
        
        # Max assignable: at most logical_cores - 1 (or logical_cores / 2 for high core counts)
        max_assignable = max(1, self._cpu_count_logical - 1)
        
        for c in [2, 3, 4, 6, 8, 12, 16]:
            if c <= max_assignable and c not in options:
                options.append(c)
                
        return sorted(options)

    def get_safe_ram_options(self) -> List[int]:
        """
        Compute safe RAM limit options in GiB based strictly on host capacity.
        Always leaves at least 2 to 3 GiB for Linux host stability.
        """
        # Host must keep at least 2.5 GB
        max_safe_ram = max(2, int(self._ram_total_gb - 2.5))
        presets = [2, 3, 4, 6, 8, 12, 16]
        options = [r for r in presets if r <= max_safe_ram]
        if not options:
            options = [max(1, int(self._ram_total_gb / 2))]
        return options

    def get_profile_settings(self, profile: str) -> Dict[str, Any]:
        """Generate safe CPU cores and RAM limits for standard profiles."""
        safe_cpus = self.get_safe_cpu_options()
        safe_rams = self.get_safe_ram_options()

        if profile == ResourceProfile.ECO:
            return {
                "profile": ResourceProfile.ECO,
                "cpu_cores": safe_cpus[0],
                "ram_gb": safe_rams[0],
                "description": "Bajo consumo de recursos. Ideal para tareas livianas o equipos con recursos limitados."
            }
        elif profile == ResourceProfile.PERFORMANCE:
            return {
                "profile": ResourceProfile.PERFORMANCE,
                "cpu_cores": safe_cpus[-1],
                "ram_gb": safe_rams[-1],
                "description": "Máximo rendimiento para juegos exigentes sin comprometer la estabilidad del sistema host."
            }
        else: # BALANCED
            cpu_idx = len(safe_cpus) // 2
            ram_idx = len(safe_rams) // 2
            return {
                "profile": ResourceProfile.BALANCED,
                "cpu_cores": safe_cpus[cpu_idx],
                "ram_gb": safe_rams[ram_idx],
                "description": "Equilibrio óptimo entre fluidez en juegos y bajo impacto en el escritorio de Linux."
            }

    def generate_cgroups_v2_spec(self, cpu_cores: int, ram_gb: int) -> Dict[str, Any]:
        """
        Calculate cgroups v2 configuration values.
        cpu.max = "<quota_us> <period_us>"
        memory.max = "<bytes>"
        """
        period_us = 100000 # 100ms
        quota_us = int(cpu_cores * period_us)
        memory_bytes = int(ram_gb * (1024 ** 3))

        return {
            "cpu_max": f"{quota_us} {period_us}",
            "memory_max": str(memory_bytes),
            "memory_high": str(int(memory_bytes * 0.9)), # Throttle at 90% before OOM
            "cpu_cores": cpu_cores,
            "ram_gb": ram_gb
        }
