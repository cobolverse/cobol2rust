       IDENTIFICATION DIVISION.
       PROGRAM-ID. FUNCUPPER.
      * cobol2rust#42: FUNCTION UPPER-CASE / LOWER-CASE on the classic
      * backend (the machine runtime"s M_ALNUM_FUNCS already had them).
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 S PIC X(20) VALUE "hello world".
       01 OUT PIC X(20).
       01 M1 PIC 9(3) VALUE 17.
       01 M2 PIC 9(3) VALUE 5.
       01 MR PIC 9(3).
       PROCEDURE DIVISION.
           MOVE FUNCTION UPPER-CASE(S) TO OUT
           DISPLAY "[" OUT "]"
           MOVE FUNCTION LOWER-CASE("MiXeD CaSe") TO OUT
           DISPLAY "[" OUT "]"
           DISPLAY "[" FUNCTION UPPER-CASE("abc123") "]"
           COMPUTE MR = FUNCTION MOD(M1, M2)
           DISPLAY "MR=" MR
           STOP RUN.
