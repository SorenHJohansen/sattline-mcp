"""Synthetic SattLine sources used by tool tests."""

from __future__ import annotations

RECORD_SOURCE = """"Syntax version 2.23, date: 2026-06-19-12:00:00.000 N"
"Original file date: ---"
"Program date: 2026-06-19-12:00:00.000, name: Main"

BasePicture Invocation
   ( 0.0 , 0.0 , 0.0 , 1.0 , 1.0
    ) : MODULEDEFINITION DateCode_ 1

TYPEDEFINITIONS
   Pair = RECORD DateCode_ 1
      Left: integer  := 0;
      Right: integer  := 1;
   ENDDEF (*Pair*);

LOCALVARIABLES
   P: Pair  := Default;
   A, B: integer;
   Count: integer  := 0;

ModuleDef
ClippingBounds = ( -1.0 , -1.0 ) ( 1.0 , 1.0 )
ModuleCode
   EQUATIONBLOCK MainEq COORD 0.0, 0.0 OBJSIZE 1.0, 1.0 :
      P.Left = Count;
      Count = Pair.Right;

ENDDEF (*Main*);
"""

CONTRACT_SOURCE = """"Syntax version 2.23, date: 2026-06-19-12:00:00.000 N"
"Original file date: ---"
"Program date: 2026-06-19-12:00:00.000, name: Main"
(* Contract fixture. *)

BasePicture Invocation
   ( 0.0 , 0.0 , 0.0 , 1.0 , 1.0
    ) : MODULEDEFINITION DateCode_ 1

TYPEDEFINITIONS
   BlockType = MODULEDEFINITION DateCode_ 1
   MODULEPARAMETERS
      Gain: real  := 1.0;
      Enable: boolean  := True;
   LOCALVARIABLES
      MaxLimit: integer Const  := 100;
      Active: boolean State  := False;
      Saved: real OpSave  := 2.0;
      Output: real  := 0.0;
   ModuleDef
   ClippingBounds = ( -1.0 , -1.0 ) ( 1.0 , 1.0 )
   ModuleCode
   EQUATIONBLOCK BlockEq COORD 0.0, 0.0 OBJSIZE 1.0, 1.0 :
      Output = Gain;
   ENDDEF (*BlockType*);

LOCALVARIABLES
   Setpoint: real  := 50.0;

SUBMODULES
   First Invocation
      ( 0.0 , 0.0 , 0.0 , 0.5 , 0.5
       ) : BlockType (
      Gain => Setpoint,
      Missing => Ghost);
   Second Invocation
      ( 0.5 , 0.0 , 0.0 , 0.5 , 0.5
       ) : BlockType (
      Gain => Setpoint);

ModuleDef
ClippingBounds = ( -1.0 , -1.0 ) ( 1.0 , 1.0 )
ModuleCode
   EQUATIONBLOCK MainEq COORD 0.0, 0.0 OBJSIZE 1.0, 1.0 :
      Setpoint = Setpoint + Nope;

ENDDEF (*Main*);
"""
