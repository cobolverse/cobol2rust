>>SOURCE FORMAT FREE
      * Free-form source (audit S02): the >>SOURCE FORMAT FREE directive
      * switches off all column-7 semantics (sequence area, continuation,
      * debug/eject lines) for the whole compilation unit.
      IDENTIFICATION DIVISION.
      PROGRAM-ID. FREEFMT.
      DATA DIVISION.
      WORKING-STORAGE SECTION.
      01 A PIC 9 VALUE 6.
      PROCEDURE DIVISION.
          DISPLAY A.
          STOP RUN.
