"""Select the GPU renderer by default; keep an explicit CPU compatibility mode."""
import os
if os.environ.get('ATOMSK_RENDERER')=='cpu' or os.environ.get('QT_QPA_PLATFORM')=='offscreen':
    from cpu_atom_view import View
else:
    try:
        from gpu_atom_view import GPUView as View
    except ImportError:
        from cpu_atom_view import View
