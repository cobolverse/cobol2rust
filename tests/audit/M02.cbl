       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N PIC 9(4) VALUE 42.
       01 X PIC X(6).
       01 Y PIC X(4) VALUE "0123".
       01 M PIC 9(3).
       PROCEDURE DIVISION.
           MOVE N TO X.
           MOVE Y TO M.
           DISPLAY "[" X "][" M "]".
           STOP RUN.
