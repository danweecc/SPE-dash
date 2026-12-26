ENTRY(_start)
SECTIONS {
  .vector 0x9d000200 : { KEEP(*(.vector)) }
  .start 0x9d001000 : { KEEP(*(.start)) }
  .idle 0x9d001100 : { KEEP(*(.idle)) }
  .text 0x9d002000 : { *(.text .text.*) }
  .rodata : { *(.rodata .rodata.* .srodata*) }
  .data : { *(.data .data.* .sdata .sdata.*) }
  ASSERT(SIZEOF(.data) == 0, "Use explicit initialization")
  .bss 0xa0000100 (NOLOAD) : {
    __zero = .;
    KEEP(*(.report))
    *(.bss .bss.* .sbss .sbss.* COMMON)
    . = ALIGN(4);
    __end = .;
  }
  ASSERT(__end <= 0xa0005000, "RAM overlap")
  /DISCARD/ : { *(.MIPS.abiflags .reginfo .pdr .comment .note* .eh_frame* .got) }
}
