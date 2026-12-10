class TickBitmap:
    """
    Manages tick bitmap for Uniswap V3 tick tracking
    Based on https://github.com/Uniswap/v3-core/blob/main/contracts/libraries/TickBitmap.sol
    """
    
    def __init__(self):
        self.bitmap: dict[int, int] = {}
    
    def flip_tick(self, tick: int, tick_spacing: int):
        """
        Flip the state of a tick in the bitmap
        """
        if tick % tick_spacing != 0:
            raise ValueError("Tick not aligned to tick spacing")
        
        # Compress tick to bitmap index
        compressed = tick // tick_spacing
        
        # Each word in the bitmap has 256 bits
        word_pos = compressed >> 8
        bit_pos = compressed % 256
        
        if word_pos not in self.bitmap:
            self.bitmap[word_pos] = 0
        
        # Flip the bit
        self.bitmap[word_pos] ^= (1 << bit_pos)
    
    def next_initialized_tick_within_one_word(
        self,
        tick: int,
        tick_spacing: int,
        lte: bool
    ) -> tuple[int, bool]:
        """
        Find the next initialized tick within the same word
        Returns (next_tick, initialized)
        """
        compressed = tick // tick_spacing
        word_pos = compressed >> 8
        bit_pos = compressed % 256
        
        if word_pos not in self.bitmap:
            return (tick, False)
        
        word = self.bitmap[word_pos]
        
        if lte:
            # Search for next initialized tick at or below
            mask = (1 << (bit_pos + 1)) - 1
            masked = word & mask
            
            if masked == 0:
                return (tick, False)
            
            # Find highest set bit
            next_bit = masked.bit_length() - 1
            next_compressed = (word_pos << 8) + next_bit
            return (next_compressed * tick_spacing, True)
        else:
            # Search for next initialized tick above
            mask = ~((1 << bit_pos) - 1) & ((1 << 256) - 1)
            masked = word & mask
            
            if masked == 0:
                return (tick, False)
            
            # Find lowest set bit
            next_bit = (masked & -masked).bit_length() - 1
            next_compressed = (word_pos << 8) + next_bit
            return (next_compressed * tick_spacing, True)
    
    def is_initialized(self, tick: int, tick_spacing: int) -> bool:
        """Check if a tick is initialized"""
        compressed = tick // tick_spacing
        word_pos = compressed >> 8
        bit_pos = compressed % 256
        
        if word_pos not in self.bitmap:
            return False
        
        return (self.bitmap[word_pos] >> bit_pos) & 1 == 1
