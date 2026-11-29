"""CPU subclass with cassette I/O hooks."""

from MC6809.components.cpu6809 import CPU


class CassetteCPU(CPU):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cassette = None

    def get_and_call_next_op(self):
        pc = self.program_counter.value
        if self.cassette is not None and pc == 0xB9CF:
            # Write-byte routine entry: A holds the byte.
            self.cassette.on_write(self.accu_a.value)
            # Return from subroutine (pop return address from S).
            s = self.system_stack_pointer.value
            ret = self.memory.read_word(s)
            self.system_stack_pointer.set((s + 2) & 0xFFFF)
            self.program_counter.set(ret)
            return
        return super().get_and_call_next_op()
