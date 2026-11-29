"""CPU subclass with cassette round-trip handling."""

from MC6809.components.cpu6809 import CPU


class CassetteCPU(CPU):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cassette = None
        self.machine = None

    def get_and_call_next_op(self):
        pc = self.program_counter.value
        # Capture bytes written by the ROM's cassette write routine.
        if self.cassette is not None and pc == 0xB9CF:
            self.cassette.on_write(self.accu_a.value)
            s = self.system_stack_pointer.value
            ret = self.memory.read_word(s)
            self.system_stack_pointer.set((s + 2) & 0xFFFF)
            self.program_counter.set(ret)
            result = None
        else:
            result = super().get_and_call_next_op()

        m = self.machine
        if m is not None:
            # Flush captured bytes after CSAVE completes.
            if getattr(m, "_csave_pending", False):
                lines = m.periphery.output_lines
                if lines and lines[-1].strip() == "OK":
                    try:
                        m.cassette._flush_output()
                    except Exception:
                        pass
                    try:
                        m._last_saved_lines = m.get_basic_program()
                    except Exception:
                        pass
                    m._csave_pending = False
            # Inject saved program after CLOAD's OK.
            if getattr(m, "_cload_pending", False):
                lines = m.periphery.output_lines
                if lines and lines[-1].strip() == "OK":
                    if m._last_saved_lines:
                        try:
                            m.inject_basic_program("\n".join(m._last_saved_lines))
                        except Exception:
                            pass
                    m._cload_pending = False
        return result
