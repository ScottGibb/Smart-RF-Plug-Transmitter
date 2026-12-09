SECTIONS
{
  .rf_metadata : { KEEP(*(.rodata.metadata)) }
}
INSERT AFTER .rodata;
