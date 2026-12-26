ENTRY(_start)
SECTIONS {
  . = 0;
  .text : { KEEP(*(.text.boot)) *(.text .text.*) }
  .rodata : { *(.rodata .rodata.*) }
  .data : { *(.data .data.*) *(.got .got.*) }
  .bss : { *(.bss .bss.* COMMON) }
  /DISCARD/ : { *(.eh_frame*) *(.comment) *(.note.*) *(.llvm_addrsig) }
  ASSERT(_start == 0, "entry must be at 0")
  ASSERT(SIZEOF(.data) == 0, "no globals or relocations")
  ASSERT(SIZEOF(.bss) == 0, "no bss")
  ASSERT(. < 0xc000, "code overlaps reserved stack")
}
