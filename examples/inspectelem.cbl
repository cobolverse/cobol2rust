       IDENTIFICATION DIVISION.
       PROGRAM-ID. INSPECTELEM.
      * cobol2rust#42: INSPECT must accept a subscripted PIC X element
      * as its subject, not just a plain field.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 TBL.
          05 T OCCURS 3 TIMES PIC X(5) VALUE "abcde".
       01 CNT PIC 9(3) VALUE 0.
       01 FLD PIC X(10) VALUE "banana".
       PROCEDURE DIVISION.
           MOVE "xyzzy" TO T(2)
           INSPECT T(1) REPLACING ALL "a" BY "z"
           INSPECT T(2) REPLACING ALL "z" BY "s"
           INSPECT T(3) TALLYING CNT FOR ALL "c"
           INSPECT FLD REPLACING ALL "a" BY "o"
           DISPLAY "[" T(1) "][" T(2) "][" T(3) "]"
           DISPLAY "[" FLD "] CNT=" CNT
           STOP RUN.
